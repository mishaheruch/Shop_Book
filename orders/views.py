import json
import logging
from decimal import Decimal
import stripe
from django.conf import settings
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db import transaction
from django.http import Http404, HttpResponse, HttpResponseBadRequest, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils.translation import gettext as _
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_POST

from catalog.models import Book
from .cart import Cart
from .forms import CheckoutForm
from .models import (
    Order, OrderItem, Status, PaymentStatus, PaymentMethod, StripeWebhookEvent,
)


logger = logging.getLogger(__name__)

RECENT_ORDERS_SESSION_KEY = "recent_orders"
# Карткове замовлення, створене з поточного кошика й ще не оплачене.
CHECKOUT_ORDER_SESSION_KEY = "checkout_order"

STRIPE_PAID_EVENTS = {
    "checkout.session.completed",
    "checkout.session.async_payment_succeeded",
}
STRIPE_FAILED_EVENT = "checkout.session.async_payment_failed"
STRIPE_SUPPORTED_EVENTS = STRIPE_PAID_EVENTS | {STRIPE_FAILED_EVENT}


__all__ = (
    "cart_detail", "cart_add", "cart_update", "checkout", "order_success",
    "my_orders", "payment_success", "payment_cancelled", "stripe_webhook",
    "order_status_api",
)


class CheckoutError(Exception):
    """Кошик не можна перетворити на замовлення; текст помилки бачить покупець."""


def _to_minor_units(amount):
    """Переводить суму в копійки (цілі одиниці, з якими працює Stripe)."""
    return int((amount * 100).quantize(Decimal("1")))


def cart_detail(request):
    """
    Показує кошик із сумою за кожним товаром і загальною сумою.

    Товари, які закінчилися або були видалені, прибирає з кошика та попереджає
    покупця: інакше вони невидимі на сторінці, але блокують оформлення.
    """
    cart_session = Cart(request)
    cart = cart_session.cart
    products = Book.objects.filter(pk__in=cart.keys(), stock__gt=0)

    items = []
    total = Decimal("0.00")

    for product in products:
        quantity = int(cart[str(product.pk)])
        line_total = product.price * quantity

        items.append({
            "product": product, "quantity": quantity, "line_total": line_total,
        })
        total += line_total

    unavailable_ids = set(cart) - {str(item["product"].pk) for item in items}
    if unavailable_ids:
        for product_id in unavailable_ids:
            cart_session.remove(product_id)
        messages.warning(
            request, _("Товари, яких немає в наявності, прибрано з кошика."),
        )

    return render(
        request, "orders/cart.html", {"items": items, "total": total},
    )


@require_POST
def cart_add(request, product_id):
    """
    Додає книгу до кошика (лише POST).

    Книга має бути в наявності, інакше 404. Нечислова кількість вважається
    одиницею, а менша за 1 — повертає на сторінку книги з помилкою.
    """
    product = get_object_or_404(Book, pk=product_id, stock__gt=0)

    cart = Cart(request)

    try:
        quantity = int(request.POST.get("quantity", 1))
    except (TypeError, ValueError):
        quantity = 1

    if quantity < 1:
        messages.error(request, _("Кількість має бути більшою за нуль."))
        return redirect("catalog:book_detail", pk=product.pk)

    cart.add(product, quantity)

    messages.success(request, _("Товар додано до кошика."))
    return redirect("orders:cart")


@require_POST
def cart_update(request, product_id):
    """
    Змінює кількість товару в кошику або видаляє його (лише POST).

    Товар видаляється, якщо ``action=remove`` або кількість менша за 1.
    """
    cart = Cart(request)
    key = str(product_id)

    if key not in cart.cart:
        return redirect("orders:cart")

    action = request.POST.get("action")

    if action == "remove":
        cart.remove(product_id)
    else:
        try:
            quantity = int(request.POST.get("quantity", 1))
        except (TypeError, ValueError):
            quantity = 1

        if quantity < 1:
            cart.remove(product_id)
        else:
            cart.set_quantity(product_id, quantity)

    return redirect("orders:cart")


def _create_order_from_cart(cart, customer_data, user, unfinished_order_id=None):
    """
    Атомарно створює замовлення з кошика й повертає його.

    Якщо попередня спроба оплати карткою зупинилася до створення Stripe-сесії,
    оновлює те саме замовлення (``unfinished_order_id``), а не створює дублікат.
    Кидає ``CheckoutError``, якщо товар недоступний або його не вистачає.
    """
    with transaction.atomic():
        products = {
            str(product.pk): product
            for product in Book.objects.select_for_update().filter(
                pk__in=cart.keys(), stock__gt=0,
            ).order_by("pk")
        }
        if set(cart) != set(products):
            raise CheckoutError(
                _("Деякі товари більше недоступні. Перевірте кошик.")
            )

        quantities = {product_id: int(cart[product_id]) for product_id in products}
        if any(
            not 1 <= quantities[product_id] <= product.stock
            for product_id, product in products.items()
        ):
            raise CheckoutError(
                _("Некоректна кількість товару або недостатній запас. Перевірте кошик.")
            )

        order = Order.objects.select_for_update().filter(
            pk=unfinished_order_id, status=Status.NEW,
            payment_status=PaymentStatus.PENDING,
            stripe_checkout_session_id__isnull=True,
        ).first()

        if order is None:
            order = Order.objects.create(
                user=user, status=Status.NEW, **customer_data,
            )
        else:
            for field, value in customer_data.items():
                setattr(order, field, value)
            order.user = user
            order.save()
            order.items.all().delete()

        OrderItem.objects.bulk_create([
            OrderItem(
                order=order, product=product,
                quantity=quantities[product_id], unit_price=product.price,
            )
            for product_id, product in products.items()
        ])
        order.recalculate_totals()

    return order


def checkout(request):
    """
    Оформлює замовлення з кошика; доступно і гостям, і зареєстрованим.

    GET показує форму, POST створює замовлення. Для оплати карткою перенаправляє
    на Stripe (кошик очищується лише після оплати), для готівки — одразу на
    сторінку успіху. З порожнім кошиком повертає до кошика.
    """
    cart_session = Cart(request)

    if not cart_session.cart:
        messages.warning(request, _("Кошик порожній."))
        return redirect("orders:cart")

    form = CheckoutForm(request.POST if request.method == "POST" else None)
    if not form.is_valid():
        return render(request, "orders/checkout.html", {"form": form})

    try:
        order = _create_order_from_cart(
            cart_session.cart, form.cleaned_data,
            user=request.user if request.user.is_authenticated else None,
            unfinished_order_id=request.session.get(CHECKOUT_ORDER_SESSION_KEY),
        )
    except CheckoutError as error:
        form.add_error(None, str(error))
        return render(request, "orders/checkout.html", {"form": form})

    recent_orders = [
        pk for pk in request.session.get(RECENT_ORDERS_SESSION_KEY, []) if pk != order.pk
    ]
    request.session[RECENT_ORDERS_SESSION_KEY] = [*recent_orders, order.pk][-10:]

    if order.payment_method != PaymentMethod.CARD:
        request.session.pop(CHECKOUT_ORDER_SESSION_KEY, None)
        cart_session.clear()
        return redirect("orders:order_success", order_id=order.pk)

    request.session[CHECKOUT_ORDER_SESSION_KEY] = order.pk
    try:
        checkout_url = create_stripe_checkout_session(request, order)
    except Exception:
        # Замовлення вже збережене: повторна відправка форми використає його.
        logger.exception("Stripe Checkout error for order %s", order.order_number)
        form.add_error(
            None,
            _("Замовлення збережене, але платіжну сесію не створено. "
              "Спробуйте ще раз або зверніться до магазину."),
        )
        return render(request, "orders/checkout.html", {"form": form})

    return redirect(checkout_url)


def order_success(request, order_id):
    """
    Показує сторінку «Дякуємо за замовлення».

    Доступна власнику замовлення або гостю, який створив його в цій сесії;
    для всіх інших — 404, щоб не розкривати чужі дані.
    """
    order = get_object_or_404(Order, pk=order_id)

    is_owner = request.user.is_authenticated and order.user_id == request.user.pk
    is_recent_guest_order = order.pk in request.session.get(RECENT_ORDERS_SESSION_KEY, [])
    if not (is_owner or is_recent_guest_order):
        raise Http404

    return render(request, "orders/order_success.html", {"order": order})


@login_required
def my_orders(request):
    """Показує замовлення поточного користувача, від найновіших до найстаріших."""
    orders = Order.objects.filter(user=request.user).prefetch_related(
        "items__product").order_by("-created_at")

    return render(request, "orders/my_orders.html", {"orders": orders})


def create_stripe_checkout_session(request, order):
    """
    Створює Stripe Checkout Session для замовлення.

    Зберігає ID сесії в замовленні та повертає URL сторінки оплати.
    Кидає ``ValueError``, якщо не налаштовано ``STRIPE_SECRET_KEY``.
    """

    if not settings.STRIPE_SECRET_KEY:
        raise ValueError("Stripe secret key is not configured")

    stripe.api_key = settings.STRIPE_SECRET_KEY

    line_items = []

    for item in order.items.select_related("product").all():
        line_items.append({
            "price_data": {
                "currency": settings.STRIPE_CURRENCY,
                "product_data": {
                    "name": item.product.title,
                },
                "unit_amount": _to_minor_units(item.unit_price),
            },
            "quantity": item.quantity,
        })

    success_url = request.build_absolute_uri(
        reverse("orders:payment_success")) + "?session_id={CHECKOUT_SESSION_ID}"

    cancel_url = request.build_absolute_uri(reverse("orders:payment_cancelled")
    )

    session = stripe.checkout.Session.create(
        mode="payment",
        # payment_method_types=["card"],  # Не працює на новій версії
        line_items=line_items, customer_email=order.customer_email or None,
        client_reference_id=str(order.pk),
        metadata={
            "order_id": str(order.pk), "order_number": str(order.order_number),
        },
        success_url=success_url, cancel_url=cancel_url,
    )

    order.stripe_checkout_session_id = session.id
    order.save(update_fields=["stripe_checkout_session_id"])

    return session.url


def payment_success(request):
    """
    Сторінка повернення зі Stripe після оплати.

    Якщо webhook ще не надійшов, перевіряє оплату напряму в Stripe, але статус
    замовлення не змінює — це робить лише ``stripe_webhook``. Кошик очищує один
    раз і тільки в тій сесії, з якої оформлено оплачене замовлення.
    """
    session_id = request.GET.get("session_id")
    order = None
    if session_id:
        order = Order.objects.filter(stripe_checkout_session_id=session_id).first()
    payment_confirmed = bool(order and order.payment_status == PaymentStatus.PAID)

    if order and not payment_confirmed and settings.STRIPE_SECRET_KEY:
        try:
            stripe.api_key = settings.STRIPE_SECRET_KEY
            session = stripe.checkout.Session.retrieve(session_id).to_dict()
            metadata = session.get("metadata") or {}
            payment_confirmed = (
                session.get("payment_status") == "paid"
                and str(session.get("client_reference_id")) == str(order.pk)
                and str(metadata.get("order_id")) == str(order.pk)
            )
        except stripe.StripeError:
            logger.exception("Could not verify Stripe Checkout session")

    if payment_confirmed and request.session.get(CHECKOUT_ORDER_SESSION_KEY) == order.pk:
        Cart(request).clear()
        del request.session[CHECKOUT_ORDER_SESSION_KEY]

    return render(
        request,
        "orders/payment_success.html",
        {"payment_confirmed": payment_confirmed},
    )


def payment_cancelled(request):
    """Сторінка, на яку Stripe повертає покупця, якщо він скасував оплату."""
    return render(request, "orders/payment_cancelled.html")


def _parse_stripe_event(payload, signature):
    """
    Перевіряє підпис webhook і повертає ``(event_id, event_type, session)``.

    Підтримує звичайні події (v1) та «тонкі» (v2), для яких сесію треба
    дозавантажити зі Stripe (без ``STRIPE_SECRET_KEY`` це ``StripeError``).
    Для непотрібних магазину подій ``session`` — ``None``.
    """
    payload_data = json.loads(payload)
    if not isinstance(payload_data, dict):
        raise ValueError("Invalid webhook payload")

    if payload_data.get("object") == "v2.core.event":
        client = stripe.StripeClient(settings.STRIPE_SECRET_KEY or None)
        notification = client.parse_event_notification(
            payload, signature, settings.STRIPE_WEBHOOK_SECRET,
        )
        event_type = notification.type.removeprefix("v1.")
        if event_type not in STRIPE_SUPPORTED_EVENTS:
            return notification.id, event_type, None

        related_object = notification.fetch_related_object()
        session = related_object.to_dict() if related_object else {}
        return notification.id, event_type, session

    event = stripe.Webhook.construct_event(
        payload, signature, settings.STRIPE_WEBHOOK_SECRET,
    ).to_dict()
    event_type = event["type"].removeprefix("v1.")
    if event_type not in STRIPE_SUPPORTED_EVENTS:
        return event["id"], event_type, None

    return event["id"], event_type, event["data"]["object"]


def _payment_matches_order(order, session):
    """Перевіряє, що сума та валюта платежу збігаються із замовленням."""
    return (
        session.get("amount_total") == _to_minor_units(order.total_amount)
        and (session.get("currency") or "").lower() == settings.STRIPE_CURRENCY.lower()
    )


def _apply_payment_event(order, event_type, session):
    """Оновлює статус оплати; повернені кошти пізня подія не перезаписує."""
    if order.payment_status == PaymentStatus.REFUNDED:
        return

    if event_type in STRIPE_PAID_EVENTS:
        if session.get("payment_status") == "paid":
            order.payment_status = PaymentStatus.PAID
    elif order.payment_status != PaymentStatus.PAID:
        order.payment_status = PaymentStatus.FAILED


@csrf_exempt
@require_POST
def stripe_webhook(request):
    """
    Обробляє webhook-події від Stripe та оновлює статус оплати замовлення.

    Кожна подія обробляється один раз (``StripeWebhookEvent``). Відповіді:
    200 — оброблено або подія не потрібна, 400 — некоректні дані чи сума,
    500 — тимчасова помилка, після якої Stripe надішле подію повторно.
    """
    if not settings.STRIPE_WEBHOOK_SECRET:
        logger.error("Stripe webhook secret is not configured")
        return HttpResponse(status=500)

    try:
        event_id, event_type, session = _parse_stripe_event(
            request.body, request.headers.get("Stripe-Signature"),
        )
    except (ValueError, stripe.SignatureVerificationError) as error:
        logger.warning("Invalid Stripe webhook: %s", error)
        return HttpResponseBadRequest("Invalid webhook")
    except stripe.StripeError:
        logger.exception("Failed to fetch related object from Stripe")
        return HttpResponse(status=500)

    if session is None:
        return HttpResponse(status=200)

    session_id = session.get("id")
    order_id = (session.get("metadata") or {}).get("order_id")
    if not session_id or not order_id:
        return HttpResponseBadRequest("Missing order information")

    try:
        with transaction.atomic():
            order = Order.objects.select_for_update().get(
                pk=order_id, stripe_checkout_session_id=session_id,
            )

            if not _payment_matches_order(order, session):
                logger.error(
                    "Stripe payment amount mismatch for order %s", order.order_number,
                )
                return HttpResponse(status=400)

            # Не відмічаємо невалідну подію як оброблену.
            _event, created = StripeWebhookEvent.objects.get_or_create(
                event_id=event_id, defaults={"event_type": event_type},
            )
            if not created:
                return HttpResponse(status=200)

            payment_intent = session.get("payment_intent")
            if isinstance(payment_intent, dict):
                payment_intent = payment_intent.get("id")
            if payment_intent:
                order.stripe_payment_intent_id = payment_intent

            _apply_payment_event(order, event_type, session)
            order.save(update_fields=[
                "payment_status", "stripe_payment_intent_id", "updated_at",
            ])

    except Order.DoesNotExist:
        logger.error("Order not found for Stripe session %s", session_id)
        return HttpResponse(status=500)
    except Exception:
        logger.exception("Stripe webhook processing error: %s", event_id)
        return HttpResponse(status=500)

    return HttpResponse(status=200)


async def order_status_api(request, order_id):
    """
    JSON API: статус замовлення та оплати поточного користувача.

    401 — без авторизації, 404 — замовлення не існує або належить іншому.
    """
    user = await request.auser()
    if not user.is_authenticated:
        return JsonResponse({"error": _("Потрібна авторизація.")}, status=401)

    try:
        order = await Order.objects.aget(pk=order_id, user=user)
    except Order.DoesNotExist:
        return JsonResponse({"error": _("Замовлення не знайдено.")}, status=404)

    items_count = await order.items.acount()
    return JsonResponse({
        "order_number": str(order.order_number),
        "status": order.status,
        "status_display": str(order.get_status_display()),
        "payment_status": order.payment_status,
        "payment_status_display": str(order.get_payment_status_display()),
        "total_amount": str(order.total_amount),
        "items_count": items_count,
    })
