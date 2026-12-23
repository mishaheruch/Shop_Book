"""Регресійні тести на проблеми, знайдені під час AI code review (див. AI_REVIEW.md)."""
import json
from datetime import timedelta
from decimal import Decimal
from unittest.mock import Mock, patch

import stripe
from django.db import connection
from django.test import TestCase, override_settings
from django.test.utils import CaptureQueriesContext
from django.urls import reverse
from django.utils import timezone

from catalog.factories import BookFactory
from orders.factories import OrderFactory, OrderItemFactory
from orders.models import DeliveryMethod, Order, PaymentMethod, PaymentStatus

STRIPE_SETTINGS = {
    "STRIPE_SECRET_KEY": "sk_test_dummy",
    "STRIPE_WEBHOOK_SECRET": "whsec_test_dummy",
    "STRIPE_CURRENCY": "uah",
}


def checkout_data(**overrides):
    data = {
        "customer_name": "Іван Петренко", "customer_phone": "+380501234567",
        "customer_email": "", "delivery_address": "м. Київ",
        "delivery_method": DeliveryMethod.PICKUP.value,
        "payment_method": PaymentMethod.CASH.value, "comment": "",
    }
    data.update(overrides)
    return data


@override_settings(**STRIPE_SETTINGS)
class CheckoutReviewTests(TestCase):
    def setUp(self):
        self.book = BookFactory(title="Дюна", price=Decimal("300.00"), stock=5)
        self.client.post(reverse("orders:cart_add", args=[self.book.pk]), {"quantity": 2})

    @patch("orders.views.stripe.checkout.Session.create")
    def test_retry_after_stripe_error_reuses_the_same_order(self, mock_create):
        # Generated with AI, reviewed and modified
        mock_create.side_effect = [
            stripe.APIConnectionError("down"),
            Mock(id="cs_test_retry", url="https://checkout.stripe.com/retry"),
        ]
        data = checkout_data(payment_method=PaymentMethod.CARD.value)

        self.client.post(reverse("orders:checkout"), data)
        response = self.client.post(reverse("orders:checkout"), {**data, "customer_name": "Олена"})

        self.assertRedirects(response, "https://checkout.stripe.com/retry", fetch_redirect_response=False)
        order = Order.objects.get()
        self.assertEqual(order.customer_name, "Олена")
        self.assertEqual(order.stripe_checkout_session_id, "cs_test_retry")
        self.assertEqual(order.items.get().quantity, 2)
        self.assertEqual(order.total_amount, Decimal("600.00"))

    @patch("orders.views.stripe.checkout.Session.create")
    def test_order_with_stripe_session_is_not_reused(self, mock_create):
        # Generated with AI, reviewed and modified
        mock_create.side_effect = [
            Mock(id="cs_test_1", url="https://checkout.stripe.com/1"),
            Mock(id="cs_test_2", url="https://checkout.stripe.com/2"),
        ]
        data = checkout_data(payment_method=PaymentMethod.CARD.value)

        self.client.post(reverse("orders:checkout"), data)
        self.client.post(reverse("orders:checkout"), data)

        # За першим посиланням ще можна заплатити, тому те замовлення не чіпаємо.
        self.assertEqual(
            set(Order.objects.values_list("stripe_checkout_session_id", flat=True)),
            {"cs_test_1", "cs_test_2"},
        )

    def test_unexpected_value_error_is_not_hidden(self):
        # Generated with AI, reviewed and modified
        with patch.object(Order, "recalculate_totals", side_effect=ValueError("bug")):
            with self.assertRaisesMessage(ValueError, "bug"):
                self.client.post(reverse("orders:checkout"), checkout_data())

        self.assertFalse(Order.objects.exists())

    def test_empty_form_shows_field_errors(self):
        # Generated with AI, reviewed and modified
        response = self.client.post(reverse("orders:checkout"), {})

        self.assertIn("customer_name", response.context["form"].errors)
        self.assertFalse(Order.objects.exists())

    def test_order_items_are_created_with_one_query(self):
        # Generated with AI, reviewed and modified
        self.client.post(reverse("orders:cart_add", args=[BookFactory().pk]))
        self.client.post(reverse("orders:cart_add", args=[BookFactory().pk]))

        with CaptureQueriesContext(connection) as queries:
            self.client.post(reverse("orders:checkout"), checkout_data())

        inserts = [q for q in queries if q["sql"].startswith('INSERT INTO "orders_orderitem"')]
        self.assertEqual(len(inserts), 1)
        self.assertEqual(Order.objects.get().items.count(), 3)

    def test_sold_out_book_is_removed_from_cart_with_warning(self):
        # Generated with AI, reviewed and modified
        available = BookFactory(title="Солярис")
        self.client.post(reverse("orders:cart_add", args=[available.pk]))
        self.book.stock = 0
        self.book.save()

        response = self.client.get(reverse("orders:cart"))

        self.assertContains(response, "прибрано з кошика")
        self.assertEqual(self.client.session["cart"], {str(available.pk): 1})

        self.client.post(reverse("orders:checkout"), checkout_data())
        self.assertEqual(Order.objects.get().items.get().product, available)


@override_settings(**STRIPE_SETTINGS)
class StripeWebhookReviewTests(TestCase):
    def setUp(self):
        self.order = OrderFactory(payment_method=PaymentMethod.CARD, stripe_checkout_session_id="cs_test_123")
        OrderItemFactory(order=self.order, quantity=2, unit_price=Decimal("250.00"))
        self.order.recalculate_totals()

    def post_webhook(self, event_type="checkout.session.completed", **session):
        event = {
            "id": f"evt_{event_type}",
            "type": event_type,
            "data": {"object": {
                "id": "cs_test_123",
                "metadata": {"order_id": str(self.order.pk)},
                "payment_intent": "pi_test_1",
                "amount_total": 50000,
                "currency": "uah",
                "payment_status": "paid",
                **session,
            }},
        }
        with patch("orders.views.stripe.Webhook.construct_event") as mock_construct:
            mock_construct.return_value = Mock(to_dict=Mock(return_value=event))
            return self.client.post(
                reverse("stripe_webhook"),
                data=json.dumps({"id": event["id"], "object": "event"}),
                content_type="application/json",
                HTTP_STRIPE_SIGNATURE="t=1,v1=fake",
            )

    def test_late_event_does_not_overwrite_refund(self):
        # Generated with AI, reviewed and modified
        for event_type in ("checkout.session.async_payment_succeeded", "checkout.session.async_payment_failed"):
            with self.subTest(event_type=event_type):
                Order.objects.filter(pk=self.order.pk).update(payment_status=PaymentStatus.REFUNDED)

                response = self.post_webhook(event_type)

                self.assertEqual(response.status_code, 200)
                self.order.refresh_from_db()
                self.assertEqual(self.order.payment_status, PaymentStatus.REFUNDED)

    def test_payment_updates_modification_date(self):
        # Generated with AI, reviewed and modified
        old_date = timezone.now() - timedelta(days=1)
        Order.objects.filter(pk=self.order.pk).update(updated_at=old_date)

        self.post_webhook()

        self.order.refresh_from_db()
        self.assertEqual(self.order.payment_status, PaymentStatus.PAID)
        self.assertGreater(self.order.updated_at, old_date)

    def test_unpaid_completed_session_keeps_order_pending(self):
        # Generated with AI, reviewed and modified
        response = self.post_webhook(payment_status="unpaid")

        self.assertEqual(response.status_code, 200)
        self.order.refresh_from_db()
        self.assertEqual(self.order.payment_status, PaymentStatus.PENDING)

    def test_unknown_order_returns_500_so_stripe_retries(self):
        # Generated with AI, reviewed and modified
        response = self.post_webhook(metadata={"order_id": "999999"})

        self.assertEqual(response.status_code, 500)

    def post_thin_event(self):
        return self.client.post(
            reverse("stripe_webhook"),
            data=json.dumps({"id": "evt_thin", "object": "v2.core.event"}),
            content_type="application/json",
            HTTP_STRIPE_SIGNATURE="t=1,v1=fake",
        )

    @patch("orders.views.stripe.StripeClient")
    def test_thin_event_loads_session_from_stripe(self, mock_client):
        # Generated with AI, reviewed and modified
        notification = mock_client.return_value.parse_event_notification.return_value
        notification.id = "evt_thin"
        notification.type = "v1.checkout.session.completed"
        notification.fetch_related_object.return_value.to_dict.return_value = {
            "id": "cs_test_123", "metadata": {"order_id": str(self.order.pk)},
            "payment_intent": {"id": "pi_thin"}, "amount_total": 50000,
            "currency": "uah", "payment_status": "paid",
        }

        response = self.post_thin_event()

        self.assertEqual(response.status_code, 200)
        self.order.refresh_from_db()
        self.assertEqual(self.order.payment_status, PaymentStatus.PAID)
        self.assertEqual(self.order.stripe_payment_intent_id, "pi_thin")

    @override_settings(STRIPE_SECRET_KEY="")
    def test_secret_key_is_required_only_for_thin_events(self):
        # Generated with AI, reviewed and modified
        self.assertEqual(self.post_thin_event().status_code, 500)
        self.assertEqual(self.post_webhook().status_code, 200)


@override_settings(**STRIPE_SETTINGS)
class PaymentSuccessReviewTests(TestCase):
    def setUp(self):
        self.book = BookFactory()
        self.client.post(reverse("orders:cart_add", args=[self.book.pk]))
        with patch("orders.views.stripe.checkout.Session.create") as mock_create:
            mock_create.return_value = Mock(id="cs_test_123", url="https://checkout.stripe.com/test")
            self.client.post(
                reverse("orders:checkout"), checkout_data(payment_method=PaymentMethod.CARD.value),
            )
        Order.objects.update(payment_status=PaymentStatus.PAID)
        self.url = reverse("orders:payment_success") + "?session_id=cs_test_123"

    def test_page_refresh_does_not_clear_new_cart(self):
        # Generated with AI, reviewed and modified
        self.client.get(self.url)
        self.assertNotIn("cart", self.client.session)
        self.client.post(reverse("orders:cart_add", args=[self.book.pk]))

        response = self.client.get(self.url)

        self.assertTrue(response.context["payment_confirmed"])
        self.assertEqual(self.client.session["cart"], {str(self.book.pk): 1})

    def test_foreign_payment_link_does_not_clear_cart(self):
        # Generated with AI, reviewed and modified
        visitor = self.client_class()
        visitor.post(reverse("orders:cart_add", args=[self.book.pk]))

        visitor.get(self.url)

        self.assertIn("cart", visitor.session)

    def test_missing_session_id_shows_processing_page_without_order_query(self):
        # Generated with AI, reviewed and modified
        with patch("orders.views.Order.objects.filter") as mock_filter:
            response = self.client.get(reverse("orders:payment_success"))

        mock_filter.assert_not_called()
        self.assertFalse(response.context["payment_confirmed"])
