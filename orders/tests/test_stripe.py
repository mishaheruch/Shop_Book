import json
from decimal import Decimal
from unittest.mock import Mock, patch

import stripe
from django.test import RequestFactory, TestCase, override_settings
from django.urls import reverse

from catalog.factories import BookFactory
from orders.factories import OrderFactory, OrderItemFactory
from orders.models import PaymentMethod, PaymentStatus, StripeWebhookEvent
from orders.views import create_stripe_checkout_session

STRIPE_SETTINGS = {
    "STRIPE_SECRET_KEY": "sk_test_dummy",
    "STRIPE_WEBHOOK_SECRET": "whsec_test_dummy",
    "STRIPE_CURRENCY": "uah",
}


@override_settings(**STRIPE_SETTINGS)
class CreateCheckoutSessionTests(TestCase):
    def setUp(self):
        self.order = OrderFactory(customer_email="buyer@example.com")
        OrderItemFactory(
            order=self.order, product=BookFactory(title="Дюна"),
            quantity=2, unit_price=Decimal("199.99"),
        )
        self.request = RequestFactory().get("/")

    @patch("orders.views.stripe.checkout.Session.create")
    def test_create_session(self, mock_create):
        mock_create.return_value = Mock(id="cs_test_123", url="https://checkout.stripe.com/test")

        url = create_stripe_checkout_session(self.request, self.order)

        self.assertEqual(url, "https://checkout.stripe.com/test")
        mock_create.assert_called_once()
        kwargs = mock_create.call_args.kwargs
        self.assertEqual(kwargs["line_items"][0]["price_data"]["unit_amount"], 19999)
        self.assertEqual(kwargs["line_items"][0]["quantity"], 2)
        self.assertEqual(kwargs["metadata"]["order_id"], str(self.order.pk))
        self.order.refresh_from_db()
        self.assertEqual(self.order.stripe_checkout_session_id, "cs_test_123")

    @override_settings(STRIPE_SECRET_KEY="")
    def test_missing_secret_key_raises_error(self):
        with self.assertRaises(ValueError):
            create_stripe_checkout_session(self.request, self.order)


@override_settings(**STRIPE_SETTINGS)
class StripeWebhookTests(TestCase):
    def setUp(self):
        self.order = OrderFactory(payment_method=PaymentMethod.CARD, stripe_checkout_session_id="cs_test_123")
        OrderItemFactory(order=self.order, quantity=2, unit_price=Decimal("250.00"))
        self.order.recalculate_totals()

    def make_event(self, event_type="checkout.session.completed", amount=50000, event_id="evt_1"):
        return {
            "id": event_id,
            "type": event_type,
            "data": {"object": {
                "id": "cs_test_123",
                "metadata": {"order_id": str(self.order.pk)},
                "payment_intent": "pi_test_1",
                "amount_total": amount,
                "currency": "uah",
                "payment_status": "paid",
            }},
        }

    def post_webhook(self, event):
        with patch("orders.views.stripe.Webhook.construct_event") as mock_construct:
            mock_construct.return_value = Mock(to_dict=Mock(return_value=event))
            return self.client.post(
                reverse("stripe_webhook"),
                data=json.dumps({"id": event["id"], "object": "event"}),
                content_type="application/json",
                HTTP_STRIPE_SIGNATURE="t=1,v1=fake",
            )

    def test_completed_event_marks_order_paid(self):
        response = self.post_webhook(self.make_event())

        self.assertEqual(response.status_code, 200)
        self.order.refresh_from_db()
        self.assertEqual(self.order.payment_status, PaymentStatus.PAID)
        self.assertEqual(self.order.stripe_payment_intent_id, "pi_test_1")

    def test_same_event_is_processed_once(self):
        self.post_webhook(self.make_event())
        response = self.post_webhook(self.make_event())

        self.assertEqual(response.status_code, 200)
        self.assertEqual(StripeWebhookEvent.objects.filter(event_id="evt_1").count(), 1)

    def test_async_payment_failed(self):
        self.post_webhook(self.make_event(event_type="checkout.session.async_payment_failed"))

        self.order.refresh_from_db()
        self.assertEqual(self.order.payment_status, PaymentStatus.FAILED)

    def test_amount_mismatch_is_rejected(self):
        response = self.post_webhook(self.make_event(amount=1))

        self.assertEqual(response.status_code, 400)
        self.order.refresh_from_db()
        self.assertEqual(self.order.payment_status, PaymentStatus.PENDING)

    def test_unsupported_event_is_ignored(self):
        response = self.post_webhook(self.make_event(event_type="customer.created"))

        self.assertEqual(response.status_code, 200)
        self.assertFalse(StripeWebhookEvent.objects.exists())

    def test_invalid_signature(self):
        response = self.client.post(
            reverse("stripe_webhook"),
            data=json.dumps(self.make_event()),
            content_type="application/json",
            HTTP_STRIPE_SIGNATURE="t=1,v1=invalid",
        )

        self.assertEqual(response.status_code, 400)

    @override_settings(STRIPE_WEBHOOK_SECRET="")
    def test_missing_webhook_secret(self):
        response = self.client.post(reverse("stripe_webhook"), data="{}", content_type="application/json")

        self.assertEqual(response.status_code, 500)

    def test_webhook_url_has_no_language_prefix(self):
        self.assertEqual(reverse("stripe_webhook"), "/orders/stripe/webhook/")
