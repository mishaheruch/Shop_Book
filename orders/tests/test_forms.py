from django.test import SimpleTestCase

from orders.forms import CheckoutForm
from orders.models import DeliveryMethod, PaymentMethod


class CheckoutFormTests(SimpleTestCase):
    def checkout_data(self, **overrides):
        data = {
            "customer_name": "Іван Петренко", "customer_phone": "+380501234567",
            "customer_email": "ivan@example.com", "delivery_address": "м. Київ",
            "delivery_method": DeliveryMethod.PICKUP.value,
            "payment_method": PaymentMethod.CASH.value, "comment": "",
        }
        data.update(overrides)
        return data

    def test_valid_form(self):
        self.assertTrue(CheckoutForm(data=self.checkout_data()).is_valid())

    def test_phone_is_required(self):
        form = CheckoutForm(data=self.checkout_data(customer_phone=""))

        self.assertFalse(form.is_valid())
        self.assertIn("customer_phone", form.errors)

    def test_invalid_email(self):
        form = CheckoutForm(data=self.checkout_data(customer_email="not-an-email"))

        self.assertFalse(form.is_valid())
        self.assertIn("customer_email", form.errors)

    def test_unknown_delivery_method(self):
        form = CheckoutForm(data=self.checkout_data(delivery_method="drone"))

        self.assertFalse(form.is_valid())
        self.assertIn("delivery_method", form.errors)
