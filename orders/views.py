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


__all__ = (
    "cart_detail", "cart_add", "cart_update", "checkout", "order_success",
    "my_orders", "payment_success", "payment_cancelled", "stripe_webhook",
    "order_status_api",
)


def cart_detail(request):
    cart = Cart(request).cart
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

    return render(
        request, "orders/cart.html", {"items": items, "total": total},
    )


@require_POST
def cart_add(request, product_id):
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


def checkout(request):
    cart_session = Cart(request)
    cart = cart_session.cart

    if not cart:
        messages.warning(request, _("Кошик порожній."))
        return redirect("orders:cart")

    if request.method == "POST":
        form = CheckoutForm(request.POST)
        if form.is_valid():
            try:
                with transaction.atomic():
                    products = Book.objects.filter(
                        pk__in=cart.keys(), stock__gt=0,
                    ).select_for_update()

                    products_by_id = {
                        str(product.pk): product
                        for product in products
                    }

                    if set(cart.keys()) != set(products_by_id.keys()):
                        form.add_error(
                            None,
                            _("Деякі товари більше недоступні. Перевірте кошик."),
                        )
                        raise ValueError("Недоступні товари")

                    for product_id, product in products_by_id.items():
                        quantity = int(cart[product_id])

                        if quantity < 1 or quantity > product.stock:
                            form.add_error(
                                None,
                                _("Некоректна кількість товару або недостатній запас. Перевірте кошик."),
                            )
                            raise ValueError(
                                "Некоректна кількість товару"
                            )

                    user = request.user if request.user.is_authenticated else None

                    order = Order.objects.create(
                        user=user, status=Status.NEW, **form.cleaned_data,
                    )

                    for product_id, product in products_by_id.items():
                        quantity = int(cart[product_id])

                        OrderItem.objects.create(
                            order=order, product=product, quantity=quantity,
                            unit_price=product.price,
                        )

                    order.recalculate_totals()

                recent_orders = request.session.get(RECENT_ORDERS_SESSION_KEY, [])
                request.session[RECENT_ORDERS_SESSION_KEY] = [*recent_orders, order.pk][-10:]

            except ValueError:
                pass

            else:
                # Замовлення вже створене та збережене в БД.
                if order.payment_method == PaymentMethod.CARD:
                    try:
                        checkout_url = create_stripe_checkout_session(
                            request, order,
                        )
                    except Exception:
                        logger.exception(
                            f"Stripe Checkout error for order {order.order_number}"
                        )
                        form.add_error(
                            None,
                            _("Замовлення збережене, але платіжну сесію не створено. "
                              "Спробуйте ще раз або зверніться до магазину."),
                        )
                        return render(
                            request, "orders/checkout.html", {"form": form},
                        )

                    return redirect(checkout_url)

                cart_session.clear()

                return redirect(
                    "orders:order_success", order_id=order.pk,
                )
    else:
        form = CheckoutForm()

    return render(request, "orders/checkout.html", {"form": form}, )


def order_success(request, order_id):
    order = get_object_or_404(Order, pk=order_id)

    is_owner = request.user.is_authenticated and order.user_id == request.user.pk
    is_recent_guest_order = order.pk in request.session.get(RECENT_ORDERS_SESSION_KEY, [])
    if not (is_owner or is_recent_guest_order):
        raise Http404

    return render(request, "orders/order_success.html", {"order": order})


@login_required
def my_orders(request):
    orders = Order.objects.filter(user=request.user).prefetch_related(
        "items__product").order_by("-created_at")

    return render(request, "orders/my_orders.html", {"orders": orders})

def create_stripe_checkout_session(request, order):
    """
    Створює Stripe Checkout Session для замовлення.
    """

    if not settings.STRIPE_SECRET_KEY:
        raise ValueError("Stripe secret key is not configured")

    stripe.api_key = settings.STRIPE_SECRET_KEY

    line_items = []

    for item in order.items.select_related("product").all():

        # Перетворюємо гривні у копійки.
        unit_amount = int((item.unit_price * 100).quantize(Decimal("1")))

        line_items.append({
            "price_data": {
                "currency": settings.STRIPE_CURRENCY,
                "product_data": {
                    "name": item.product.title,
                },
                "unit_amount": unit_amount,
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
    session_id = request.GET.get("session_id", "")
    order = Order.objects.filter(stripe_checkout_session_id=session_id).first()
    payment_confirmed = bool(order and order.payment_status == PaymentStatus.PAID)

    if order and session_id and not payment_confirmed and settings.STRIPE_SECRET_KEY:
        try:
            stripe.api_key = settings.STRIPE_SECRET_KEY
            session = stripe.checkout.Session.retrieve(session_id).to_dict()
            metadata = session.get("metadata") or {}
            payment_confirmed = (
                session.get("payment_status") == "paid"
                and str(session.get("client_reference_id")) == str(order.pk)
                and str(metadata.get("order_id")) == str(order.pk)
            )
        except stripe.error.StripeError:
            logger.exception("Could not verify Stripe Checkout session")

    if payment_confirmed:
        Cart(request).clear()

    return render(
        request,
        "orders/payment_success.html",
        {"payment_confirmed": payment_confirmed},
    )


def payment_cancelled(request):
    return render(request, "orders/payment_cancelled.html")

@csrf_exempt
@require_POST
def stripe_webhook(request):
    """
    Обробляє webhook-події від Stripe.
    """

    payload = request.body
    signature = request.headers.get("Stripe-Signature")

    if not settings.STRIPE_WEBHOOK_SECRET:
        logger.error("Stripe webhook secret is not configured")
        return HttpResponse(status=500)

    supported_events = {
        "checkout.session.completed",
        "checkout.session.async_payment_succeeded",
        "checkout.session.async_payment_failed",
    }

    try:
        payload_data = json.loads(payload)
        if not isinstance(payload_data, dict):
            raise ValueError("Invalid webhook payload")

        if payload_data.get("object") == "v2.core.event":
            if not settings.STRIPE_SECRET_KEY:
                logger.error("Stripe secret key is not configured")
                return HttpResponse(status=500)

            client = stripe.StripeClient(settings.STRIPE_SECRET_KEY)
            event_notif = client.parse_event_notification(
                payload, signature, settings.STRIPE_WEBHOOK_SECRET,
            )
            event_id = event_notif.id
            event_type = event_notif.type.removeprefix("v1.")

            if event_type not in supported_events:
                return HttpResponse(status=200)

            related_obj = event_notif.fetch_related_object()
            session = related_obj.to_dict() if related_obj else {}
        else:
            event = stripe.Webhook.construct_event(
                payload, signature, settings.STRIPE_WEBHOOK_SECRET,
            )
            event_data = event.to_dict()
            event_id = event_data["id"]
            event_type = event_data["type"].removeprefix("v1.")

            if event_type not in supported_events:
                return HttpResponse(status=200)

            session = event_data["data"]["object"]

    except (ValueError, stripe.error.SignatureVerificationError) as e:
        logger.warning(f"Invalid Stripe webhook: {e}")
        return HttpResponseBadRequest("Invalid webhook")
    except stripe.error.StripeError:
        logger.exception("Failed to fetch related object from Stripe")
        return HttpResponse(status=500)

    session_id = session.get("id")
    metadata = session.get("metadata") or {}
    order_id = metadata.get("order_id")

    if not session_id or not order_id:
        return HttpResponseBadRequest("Missing order information")

    try:
        with transaction.atomic():
            order = Order.objects.select_for_update().get(
                pk=order_id, stripe_checkout_session_id=session_id,
            )

            payment_intent = session.get("payment_intent")

            if isinstance(payment_intent, dict):
                payment_intent = payment_intent.get("id")

            if payment_intent:
                order.stripe_payment_intent_id = payment_intent

            expected_amount = int(
                (order.total_amount * 100).quantize(Decimal("1"))
            )
            received_amount = session.get("amount_total")
            received_currency = session.get("currency")

            if (
                received_amount != expected_amount
                or (received_currency or "").lower() != settings.STRIPE_CURRENCY.lower()
            ):
                logger.error(
                    "Stripe payment amount mismatch for order %s",
                    order.order_number,
                )
                return HttpResponse(status=400)

            # Не відмічаємо невалідну подію як оброблену.
            _event, created = StripeWebhookEvent.objects.get_or_create(
                event_id=event_id,
                defaults={"event_type": event_type},
            )
            if not created:
                return HttpResponse(status=200)

            if event_type in (
                    "checkout.session.completed",
                    "checkout.session.async_payment_succeeded",
            ):
                if session.get("payment_status") == "paid":
                    order.payment_status = PaymentStatus.PAID

            elif event_type == "checkout.session.async_payment_failed":
                if order.payment_status != PaymentStatus.PAID:
                    order.payment_status = PaymentStatus.FAILED

            order.save(
                update_fields=["payment_status", "stripe_payment_intent_id"]
            )

    except Order.DoesNotExist:
        logger.error(f"Order not found for Stripe session {session_id}")
        return HttpResponse(status=500)

    except Exception:
        logger.exception(
            f"Stripe webhook processing error: {event_id}"
        )
        return HttpResponse(status=500)

    return HttpResponse(status=200)


async def order_status_api(request, order_id):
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
