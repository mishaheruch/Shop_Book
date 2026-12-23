from decimal import Decimal
from unittest.mock import patch

from django.core import mail
from django.test import TestCase, override_settings

from catalog.factories import BookFactory
from orders.factories import OrderFactory, OrderItemFactory
from orders.signals import send_order_email


@override_settings(EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend")
class OrderEmailTests(TestCase):
    def setUp(self):
        self.order = OrderFactory(customer_name="Олена", customer_email="olena@example.com")
        OrderItemFactory(
            order=self.order, product=BookFactory(title="Дюна"),
            quantity=1, unit_price=Decimal("300.00"),
        )
        self.order.recalculate_totals()

    @patch("orders.signals.send_mail")
    def test_send_order_email_calls_send_mail(self, mock_send_mail):
        send_order_email(self.order.pk)

        mock_send_mail.assert_called_once()
        kwargs = mock_send_mail.call_args.kwargs
        self.assertEqual(kwargs["recipient_list"], ["olena@example.com"])
        self.assertIn(str(self.order.order_number), kwargs["subject"])
        self.assertIn("Дюна", kwargs["message"])

    def test_email_lands_in_outbox(self):
        send_order_email(self.order.pk)

        self.assertEqual(len(mail.outbox), 1)
        self.assertIn("Вітаємо, Олена!", mail.outbox[0].body)

    @patch("orders.signals.send_mail", side_effect=TimeoutError("SMTP timeout"))
    def test_smtp_error_is_logged_not_raised(self, mock_send_mail):
        with self.assertLogs("orders.signals", level="ERROR"):
            send_order_email(self.order.pk)

        mock_send_mail.assert_called_once()

    @override_settings(
        EMAIL_BACKEND="django.core.mail.backends.smtp.EmailBackend",
        EMAIL_HOST_PASSWORD="",
    )
    @patch("orders.signals.send_mail")
    def test_no_email_without_smtp_password(self, mock_send_mail):
        send_order_email(self.order.pk)

        mock_send_mail.assert_not_called()

    @patch("orders.signals.send_mail")
    def test_missing_order_does_nothing(self, mock_send_mail):
        send_order_email(999999)

        mock_send_mail.assert_not_called()

    @patch("orders.signals.send_order_email")
    def test_new_order_schedules_email_after_commit(self, mock_send_order_email):
        with self.captureOnCommitCallbacks(execute=True):
            order = OrderFactory(customer_email="new@example.com")

        mock_send_order_email.assert_called_once_with(order.pk)

    @patch("orders.signals.send_order_email")
    def test_order_without_email_schedules_nothing(self, mock_send_order_email):
        with self.captureOnCommitCallbacks(execute=True):
            OrderFactory(customer_email="")

        mock_send_order_email.assert_not_called()
