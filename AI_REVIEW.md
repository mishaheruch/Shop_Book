# AI Code Review

**Інструмент:** Claude Code (модель Claude Opus 5.6)
**Файл:** `orders/views.py`

У проєкті немає DRF-серіалізаторів, тому для review вибрано три найскладніші views. Разом вони утворюють ланцюжок оплати:

1. [`checkout`](#1-checkout) — створення замовлення з кошика
2. [`stripe_webhook`](#2-stripe_webhook) — обробка подій Stripe
3. [`payment_success`](#3-payment_success) — повернення покупця після оплати

**Як перевірялися рекомендації.** Для кожної підозри на баг спочатку написано тест і запущено його на старому коді. Дев'ять тестів упали, тобто проблеми реальні. Після виправлень проходять усі 152 тести проєкту, на SQLite і на PostgreSQL 16. Регресійні тести: `orders/tests/test_review_fixes.py`.

---

## 1. `checkout`

### Оригінальний код

```python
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
```

### Рекомендації AI

| № | Проблема | Рішення |
|---|---|---|
| 1.1 | **Дублікати замовлень.** Якщо Stripe не відповів, покупець бачить «Спробуйте ще раз», але повторна відправка форми створює друге замовлення. | ✅ Застосовано: незавершене замовлення запам'ятовується в сесії та використовується повторно |
| 1.2 | **Приховані помилки.** `except ValueError: pass` ховає будь-який `ValueError`, навіть баг у `recalculate_totals()`: форма просто відкривається знову без пояснень. | ✅ Застосовано: окремий виняток `CheckoutError` |
| 1.3 | **Кошик, який не можна оформити.** Якщо книга закінчилася, `cart_detail` її не показує, а `checkout` через неї відмовляє. Видалити невидимий товар неможливо. | ✅ Застосовано: `cart_detail` прибирає такі товари та показує попередження |
| 1.4 | Кожен `OrderItem` створюється окремим запитом до БД. | ✅ Застосовано: `bulk_create`, один запит |
| 1.5 | Функція на 90+ рядків, вкладеність до шести рівнів. | ✅ Застосовано: роботу з БД винесено в `_create_order_from_cart` |
| 1.6 | Залишок книг (`stock`) перевіряється, але не зменшується після замовлення, тому одну книгу можна продати двічі. | ⏸ Слушно, але не застосовано: потрібно ще вирішити, коли повертати книги на склад (скасування, неоплачена картка). Це окрема задача |
| 1.7 | Якщо покупець скасував оплату на сторінці Stripe й оформлює знову, створюється нове замовлення. | ⏸ Слушно, але не застосовано: стару сесію Stripe ще можна оплатити, тож спершу її треба закривати через API |
| 1.8 | Додати `@login_required`. | ❌ Відхилено: магазин навмисно дозволяє замовлення гостям |

### Фінальний код

```python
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
```

Виправлення 1.3 у `cart_detail`:

```python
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
```

---

## 2. `stripe_webhook`

### Оригінальний код

```python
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
```

### Рекомендації AI

| № | Проблема | Рішення |
|---|---|---|
| 2.1 | **Втрата статусу «Повернено».** Пізня подія Stripe перезаписує `REFUNDED` на `PAID` або `FAILED`. | ✅ Застосовано: `_apply_payment_event` не змінює повернені замовлення |
| 2.2 | **Дата редагування не оновлюється.** `save(update_fields=[...])` без `updated_at` не зберігає поле з `auto_now`. | ✅ Застосовано: `updated_at` додано до `update_fields` |
| 2.3 | Функція на 130+ рядків змішує перевірку підпису, звірку суми та зміну статусу. | ✅ Застосовано: винесено `_parse_stripe_event`, `_payment_matches_order`, `_apply_payment_event` |
| 2.4 | Переведення в копійки продубльовано у двох місцях. | ✅ Застосовано: `_to_minor_units` |
| 2.5 | `stripe.error.*` — старий псевдонім класів `stripe.*`; f-рядки в `logger`. | ✅ Застосовано: `stripe.StripeError` і параметри логера |
| 2.6 | Гілка v2-подій не мала жодного тесту. | ✅ Застосовано: додано два тести |
| 2.7 | Прибрати широкий `except Exception`. | ❌ Відхилено: він записує в лог ID події та повертає 500, після чого Stripe надсилає подію ще раз |

### Фінальний код

```python
def _to_minor_units(amount):
    """Переводить суму в копійки (цілі одиниці, з якими працює Stripe)."""
    return int((amount * 100).quantize(Decimal("1")))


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
```

---

## 3. `payment_success`

### Оригінальний код

```python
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
```

### Рекомендації AI

| № | Проблема | Рішення |
|---|---|---|
| 3.1 | **Оновлення сторінки очищує новий кошик.** Покупець заплатив, додав нові книги, повернувся на сторінку успіху — і кошик знову порожній. | ✅ Застосовано: кошик очищується один раз |
| 3.2 | **Чуже посилання очищує кошик.** Перевірялася лише оплата, а не те, чи замовлення оформлено з цієї сесії. | ✅ Застосовано: замовлення звіряється з `CHECKOUT_ORDER_SESSION_KEY` |
| 3.3 | Без `session_id` виконується зайвий запит до БД з порожнім рядком. | ✅ Застосовано: запит лише за наявності `session_id` |
| 3.4 | Одразу ставити замовленню статус `PAID`. | ❌ Відхилено: статус змінює лише webhook, де перевіряються підпис і сума |

### Фінальний код

```python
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
```
