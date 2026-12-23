import json
from unittest import mock

import pytest
import stripe
from django.urls import reverse

from orders.models import Order, PaymentMethod, PaymentStatus, StripeWebhookEvent
from tests.factories import BookFactory, OrderFactory, OrderItemFactory

pytestmark = [pytest.mark.django_db, pytest.mark.integration]


def card_checkout_data():
    return {
        "customer_name": "Іван",
        "customer_phone": "+380501112233",
        "customer_email": "ivan@example.com",
        "delivery_address": "Львів",
        "delivery_method": "ukrposhta",
        "payment_method": PaymentMethod.CARD,
        "comment": "",
    }


@pytest.fixture
def paid_order():
    order = OrderFactory(payment_method=PaymentMethod.CARD, stripe_checkout_session_id="cs_test_123")
    OrderItemFactory(order=order, product=BookFactory(price="250.00"), quantity=2, unit_price="250.00")
    order.recalculate_totals()
    return order


def make_event(order, event_type="checkout.session.completed", amount=50000, payment_status="paid", event_id="evt_1"):
    return {
        "id": event_id,
        "type": event_type,
        "data": {
            "object": {
                "id": order.stripe_checkout_session_id,
                "metadata": {"order_id": str(order.pk)},
                "payment_intent": "pi_test_1",
                "amount_total": amount,
                "currency": "uah",
                "payment_status": payment_status,
            }
        },
    }


def post_webhook(client, event):
    fake_event = mock.Mock()
    fake_event.to_dict.return_value = event
    with mock.patch("orders.views.stripe.Webhook.construct_event", return_value=fake_event):
        return client.post(
            reverse("stripe_webhook"),
            data=json.dumps({"id": event["id"], "object": "event"}),
            content_type="application/json",
            HTTP_STRIPE_SIGNATURE="t=1,v1=fake",
        )


def test_card_checkout_redirects_to_stripe(client, stripe_session):
    book = BookFactory()
    client.post(reverse("orders:cart_add", args=[book.pk]))

    with mock.patch("orders.views.stripe.checkout.Session.create", return_value=stripe_session) as create:
        response = client.post(reverse("orders:checkout"), card_checkout_data())

    create.assert_called_once()
    assert response.status_code == 302
    assert response.url == stripe_session.url
    order = Order.objects.get()
    assert order.stripe_checkout_session_id == "cs_test_123"
    assert order.payment_status == PaymentStatus.PENDING
    assert "cart" in client.session


def test_card_checkout_shows_error_when_stripe_fails(client):
    book = BookFactory()
    client.post(reverse("orders:cart_add", args=[book.pk]))

    with mock.patch(
        "orders.views.stripe.checkout.Session.create",
        side_effect=stripe.error.APIConnectionError("network down"),
    ):
        response = client.post(reverse("orders:checkout"), card_checkout_data())

    assert response.status_code == 200
    assert "платіжну сесію не створено" in response.content.decode()
    assert Order.objects.count() == 1


def test_payment_success_confirms_paid_session_and_clears_cart(client, paid_order):
    session = client.session
    session["cart"] = {"1": 1}
    session.save()

    stripe_response = mock.Mock()
    stripe_response.to_dict.return_value = {
        "payment_status": "paid",
        "client_reference_id": str(paid_order.pk),
        "metadata": {"order_id": str(paid_order.pk)},
    }
    with mock.patch("orders.views.stripe.checkout.Session.retrieve", return_value=stripe_response) as retrieve:
        response = client.get(reverse("orders:payment_success"), {"session_id": "cs_test_123"})

    retrieve.assert_called_once_with("cs_test_123")
    assert response.context["payment_confirmed"] is True
    assert "cart" not in client.session
    assert "Дякуємо за оплату!" in response.content.decode()


def test_payment_success_with_unpaid_session(client, paid_order):
    stripe_response = mock.Mock()
    stripe_response.to_dict.return_value = {"payment_status": "unpaid", "metadata": {}}
    with mock.patch("orders.views.stripe.checkout.Session.retrieve", return_value=stripe_response):
        response = client.get(reverse("orders:payment_success"), {"session_id": "cs_test_123"})

    assert response.context["payment_confirmed"] is False
    assert "Платіж обробляється" in response.content.decode()


def test_payment_success_survives_stripe_error(client, paid_order):
    with mock.patch(
        "orders.views.stripe.checkout.Session.retrieve",
        side_effect=stripe.error.APIConnectionError("down"),
    ):
        response = client.get(reverse("orders:payment_success"), {"session_id": "cs_test_123"})
    assert response.status_code == 200
    assert response.context["payment_confirmed"] is False


def test_payment_cancelled_page(client, db):
    response = client.get(reverse("orders:payment_cancelled"))
    assert "Оплату скасовано" in response.content.decode()


def test_webhook_marks_order_paid_once(client, paid_order):
    event = make_event(paid_order)

    first = post_webhook(client, event)
    second = post_webhook(client, event)

    assert first.status_code == 200
    assert second.status_code == 200
    paid_order.refresh_from_db()
    assert paid_order.payment_status == PaymentStatus.PAID
    assert paid_order.stripe_payment_intent_id == "pi_test_1"
    assert StripeWebhookEvent.objects.filter(event_id="evt_1").count() == 1


def test_webhook_async_payment_failed(client, paid_order):
    response = post_webhook(client, make_event(paid_order, event_type="checkout.session.async_payment_failed"))
    assert response.status_code == 200
    paid_order.refresh_from_db()
    assert paid_order.payment_status == PaymentStatus.FAILED


def test_webhook_rejects_amount_mismatch(client, paid_order):
    response = post_webhook(client, make_event(paid_order, amount=1))
    assert response.status_code == 400
    paid_order.refresh_from_db()
    assert paid_order.payment_status == PaymentStatus.PENDING
    assert not StripeWebhookEvent.objects.exists()


def test_webhook_ignores_unsupported_event(client, paid_order):
    response = post_webhook(client, make_event(paid_order, event_type="customer.created"))
    assert response.status_code == 200
    paid_order.refresh_from_db()
    assert paid_order.payment_status == PaymentStatus.PENDING


def test_webhook_rejects_invalid_signature(client, paid_order):
    response = client.post(
        reverse("stripe_webhook"),
        data=json.dumps(make_event(paid_order)),
        content_type="application/json",
        HTTP_STRIPE_SIGNATURE="t=1,v1=invalid",
    )
    assert response.status_code == 400


def test_webhook_without_secret_returns_500(client, settings, db):
    settings.STRIPE_WEBHOOK_SECRET = ""
    response = client.post(reverse("stripe_webhook"), data="{}", content_type="application/json")
    assert response.status_code == 500
