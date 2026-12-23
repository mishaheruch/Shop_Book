from decimal import Decimal

from django.test import SimpleTestCase, TestCase
from django.utils import translation

from catalog.factories import BookFactory
from orders.factories import OrderFactory, OrderItemFactory
from orders.models import OrderItem, PaymentStatus, Status, StripeWebhookEvent


class OrderItemTest(SimpleTestCase):
    def test_line_total(self):
        item = OrderItem(quantity=3, unit_price=Decimal("100.00"))

        self.assertEqual(item.line_total, Decimal("300.00"))

    def test_line_total_without_price_is_zero(self):
        self.assertEqual(OrderItem().line_total, Decimal("0.00"))


class OrderTest(TestCase):
    def setUp(self):
        self.book = BookFactory(title="Дюна", price=Decimal("300.00"))
        self.order = OrderFactory()

    def test_defaults(self):
        self.assertEqual(self.order.status, Status.NEW)
        self.assertEqual(self.order.payment_status, PaymentStatus.PENDING)
        self.assertEqual(str(self.order), str(self.order.order_number))

    def test_recalculate_totals(self):
        OrderItemFactory(order=self.order, product=self.book, quantity=2, unit_price=Decimal("300.00"))
        OrderItemFactory(order=self.order, quantity=1, unit_price=Decimal("55.50"))

        self.order.recalculate_totals()
        self.order.refresh_from_db()

        self.assertEqual(self.order.total_amount, Decimal("655.50"))
        self.assertEqual(self.order.total_quantity, 3)

    def test_recalculate_totals_without_items(self):
        self.order.recalculate_totals()

        self.assertEqual(self.order.total_amount, 0)
        self.assertEqual(self.order.total_quantity, 0)

    def test_order_item_str(self):
        item = OrderItemFactory(order=self.order, product=self.book, quantity=2)

        self.assertEqual(str(item), "Дюна × 2")

    def test_status_labels_are_translated(self):
        self.order.payment_status = PaymentStatus.PAID

        with translation.override("uk"):
            self.assertEqual(self.order.get_payment_status_display(), "Оплачено")
        with translation.override("en"):
            self.assertEqual(self.order.get_payment_status_display(), "Paid")

    def test_stripe_webhook_event_str(self):
        event = StripeWebhookEvent.objects.create(event_id="evt_1", event_type="checkout.session.completed")

        self.assertEqual(str(event), "checkout.session.completed: evt_1")
