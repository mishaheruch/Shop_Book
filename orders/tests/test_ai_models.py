"""AI-тести моделей замовлень: зв'язки, унікальність і підсумки, яких немає в test_models.py."""
from decimal import Decimal

from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.db.models import ProtectedError
from django.test import TestCase

from catalog.factories import BookFactory
from orders.factories import OrderFactory, OrderItemFactory
from orders.models import Order, OrderItem, StripeWebhookEvent


class OrderModelAITests(TestCase):
    def test_every_order_gets_its_own_number(self):
        # Generated with AI, reviewed and modified
        first, second = OrderFactory(), OrderFactory()

        self.assertNotEqual(first.order_number, second.order_number)

    def test_order_survives_user_deletion(self):
        # Generated with AI, reviewed and modified
        order = OrderFactory()

        order.user.delete()

        order.refresh_from_db()
        self.assertIsNone(order.user)

    def test_unknown_choices_are_rejected(self):
        # Generated with AI, reviewed and modified
        for field in ("status", "payment_status", "payment_method", "delivery_method"):
            with self.subTest(field=field):
                order = OrderFactory.build(user=None, **{field: "unknown"})
                with self.assertRaises(ValidationError) as error:
                    order.full_clean()
                self.assertEqual(list(error.exception.message_dict), [field])

    def test_stripe_session_id_is_unique_but_optional(self):
        # Generated with AI, reviewed and modified
        OrderFactory(stripe_checkout_session_id=None)
        OrderFactory(stripe_checkout_session_id=None)
        OrderFactory(stripe_checkout_session_id="cs_test_1")

        with self.assertRaises(IntegrityError), transaction.atomic():
            OrderFactory(stripe_checkout_session_id="cs_test_1")

    def test_totals_are_updated_after_item_removal(self):
        # Generated with AI, reviewed and modified
        order = OrderFactory()
        OrderItemFactory(order=order, quantity=3, unit_price=Decimal("0.10"))
        removed = OrderItemFactory(order=order, quantity=1, unit_price=Decimal("99.99"))
        order.recalculate_totals()
        self.assertEqual(order.total_amount, Decimal("100.29"))

        removed.delete()
        order.recalculate_totals()

        order.refresh_from_db()
        self.assertEqual(order.total_amount, Decimal("0.30"))
        self.assertEqual(order.total_quantity, 3)

    def test_totals_ignore_items_of_other_orders(self):
        # Generated with AI, reviewed and modified
        order = OrderFactory()
        OrderItemFactory(order=order, quantity=1, unit_price=Decimal("50.00"))
        OrderItemFactory(quantity=5, unit_price=Decimal("500.00"))

        order.recalculate_totals()

        self.assertEqual(order.total_amount, Decimal("50.00"))


class OrderItemModelAITests(TestCase):
    def test_items_are_deleted_together_with_order(self):
        # Generated with AI, reviewed and modified
        item = OrderItemFactory()

        item.order.delete()

        self.assertFalse(OrderItem.objects.exists())

    def test_ordered_book_cannot_be_deleted(self):
        # Generated with AI, reviewed and modified
        item = OrderItemFactory()

        with self.assertRaises(ProtectedError):
            item.product.delete()

    def test_price_in_order_does_not_follow_book_price(self):
        # Generated with AI, reviewed and modified
        book = BookFactory(price=Decimal("200.00"))
        item = OrderItemFactory(product=book, quantity=2, unit_price=book.price)

        book.price = Decimal("999.00")
        book.save()

        item.refresh_from_db()
        self.assertEqual(item.line_total, Decimal("400.00"))

    def test_line_total_without_quantity_is_zero(self):
        # Generated with AI, reviewed and modified
        self.assertEqual(OrderItem(unit_price=Decimal("10.00")).line_total, Decimal("0.00"))


class StripeWebhookEventModelAITests(TestCase):
    def test_event_id_is_unique(self):
        # Generated with AI, reviewed and modified
        StripeWebhookEvent.objects.create(event_id="evt_1", event_type="checkout.session.completed")

        with self.assertRaises(IntegrityError), transaction.atomic():
            StripeWebhookEvent.objects.create(event_id="evt_1", event_type="other")

        self.assertEqual(StripeWebhookEvent.objects.count(), 1)
        self.assertFalse(Order.objects.exists())
