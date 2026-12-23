from decimal import Decimal
from unittest.mock import Mock, patch

import stripe
from django.core import mail
from django.test import TestCase, override_settings, tag
from django.urls import reverse

from accounts.factories import UserFactory
from catalog.factories import BookFactory, CategoryFactory
from orders.models import DeliveryMethod, Order, PaymentMethod, PaymentStatus


def checkout_data(**overrides):
    data = {
        "customer_name": "Іван Петренко", "customer_phone": "+380501234567",
        "customer_email": "", "delivery_address": "м. Київ",
        "delivery_method": DeliveryMethod.NOVA_POSHTA.value,
        "payment_method": PaymentMethod.CASH.value, "comment": "",
    }
    data.update(overrides)
    return data


@tag("integration")
class ShoppingFlowTests(TestCase):
    def setUp(self):
        self.category = CategoryFactory(name="Фантастика", slug="fantasy")
        self.book = BookFactory(title="Дюна", price=Decimal("300.00"), stock=5, category=self.category)

    def test_browse_categories_to_book_and_add_to_cart(self):
        home = self.client.get(reverse("catalog:home"))
        self.assertContains(home, "Фантастика")

        category_page = self.client.get(reverse("catalog:category_books", args=["fantasy"]))
        self.assertContains(category_page, "Дюна")

        detail = self.client.get(self.book.get_absolute_url())
        self.assertContains(detail, "Додати в кошик")

        cart = self.client.post(reverse("orders:cart_add", args=[self.book.pk]), {"quantity": 2}, follow=True)
        self.assertContains(cart, "Товар додано до кошика.")
        self.assertEqual(cart.context["total"], Decimal("600.00"))

    def test_search_then_add_to_cart(self):
        BookFactory(title="Солярис")

        results = self.client.get(reverse("catalog:book_list"), {"q": "Дюна"})
        self.assertEqual(list(results.context["books"]), [self.book])

        self.client.post(reverse("orders:cart_add", args=[self.book.pk]))
        cart = self.client.get(reverse("orders:cart"))
        self.assertEqual(cart.context["items"][0]["product"], self.book)

    def test_change_quantity_then_remove_from_cart(self):
        self.client.post(reverse("orders:cart_add", args=[self.book.pk]))
        self.client.post(reverse("orders:cart_update", args=[self.book.pk]), {"quantity": 4})
        self.assertEqual(self.client.get(reverse("orders:cart")).context["total"], Decimal("1200.00"))

        self.client.post(reverse("orders:cart_update", args=[self.book.pk]), {"action": "remove"})
        cart = self.client.get(reverse("orders:cart"))
        self.assertContains(cart, "Ваш кошик порожній.")

    def test_guest_cash_checkout_to_success_page(self):
        self.client.post(reverse("orders:cart_add", args=[self.book.pk]), {"quantity": 2})

        response = self.client.post(reverse("orders:checkout"), checkout_data(), follow=True)

        order = Order.objects.get()
        self.assertIsNone(order.user)
        self.assertEqual(order.total_amount, Decimal("600.00"))
        self.assertContains(response, "Дякуємо за замовлення!")
        self.assertContains(response, str(order.order_number))
        self.assertNotIn("cart", self.client.session)

    def test_logged_in_checkout_appears_in_my_orders(self):
        user = UserFactory()
        self.client.force_login(user)
        self.client.post(reverse("orders:cart_add", args=[self.book.pk]))
        self.client.post(reverse("orders:checkout"), checkout_data())

        order = Order.objects.get()
        self.assertEqual(order.user, user)

        my_orders = self.client.get(reverse("orders:my_orders"))
        self.assertEqual(list(my_orders.context["orders"]), [order])
        self.assertContains(my_orders, "Дюна")

        status = self.client.get(reverse("orders:api_order_status", args=[order.pk])).json()
        self.assertEqual(status["payment_status"], "pending")

    @override_settings(EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend")
    def test_checkout_sends_confirmation_email(self):
        self.client.post(reverse("orders:cart_add", args=[self.book.pk]))

        with self.captureOnCommitCallbacks(execute=True):
            self.client.post(reverse("orders:checkout"), checkout_data(customer_email="ivan@example.com"))

        order = Order.objects.get()
        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(mail.outbox[0].to, ["ivan@example.com"])
        self.assertIn(str(order.order_number), mail.outbox[0].subject)

    def test_book_sold_out_while_in_cart(self):
        self.client.post(reverse("orders:cart_add", args=[self.book.pk]))
        self.book.stock = 0
        self.book.save()

        response = self.client.post(reverse("orders:checkout"), checkout_data())

        self.assertContains(response, "Деякі товари більше недоступні")
        self.assertFalse(Order.objects.exists())


@tag("integration")
@override_settings(STRIPE_SECRET_KEY="sk_test_dummy", STRIPE_CURRENCY="uah")
class CardPaymentFlowTests(TestCase):
    def setUp(self):
        self.book = BookFactory(price=Decimal("250.00"))
        self.client.post(reverse("orders:cart_add", args=[self.book.pk]))

    @patch("orders.views.stripe.checkout.Session.retrieve")
    @patch("orders.views.stripe.checkout.Session.create")
    def test_card_checkout_redirect_and_successful_payment(self, mock_create, mock_retrieve):
        mock_create.return_value = Mock(id="cs_test_123", url="https://checkout.stripe.com/test")

        response = self.client.post(reverse("orders:checkout"), checkout_data(payment_method=PaymentMethod.CARD))

        self.assertRedirects(response, "https://checkout.stripe.com/test", fetch_redirect_response=False)
        order = Order.objects.get()
        self.assertEqual(order.stripe_checkout_session_id, "cs_test_123")
        self.assertIn("cart", self.client.session)

        mock_retrieve.return_value = Mock(to_dict=Mock(return_value={
            "payment_status": "paid",
            "client_reference_id": str(order.pk),
            "metadata": {"order_id": str(order.pk)},
        }))
        success = self.client.get(reverse("orders:payment_success"), {"session_id": "cs_test_123"})

        mock_retrieve.assert_called_once_with("cs_test_123")
        self.assertTrue(success.context["payment_confirmed"])
        self.assertContains(success, "Дякуємо за оплату!")
        self.assertNotIn("cart", self.client.session)

    @patch("orders.views.stripe.checkout.Session.create", side_effect=stripe.error.APIConnectionError("down"))
    def test_stripe_unavailable_keeps_order_and_shows_error(self, mock_create):
        response = self.client.post(reverse("orders:checkout"), checkout_data(payment_method=PaymentMethod.CARD))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "платіжну сесію не створено")
        self.assertEqual(Order.objects.get().payment_status, PaymentStatus.PENDING)

    @patch("orders.views.stripe.checkout.Session.retrieve")
    @patch("orders.views.stripe.checkout.Session.create")
    def test_unpaid_session_shows_processing_page(self, mock_create, mock_retrieve):
        mock_create.return_value = Mock(id="cs_test_456", url="https://checkout.stripe.com/test")
        self.client.post(reverse("orders:checkout"), checkout_data(payment_method=PaymentMethod.CARD))
        mock_retrieve.return_value = Mock(to_dict=Mock(return_value={"payment_status": "unpaid"}))

        response = self.client.get(reverse("orders:payment_success"), {"session_id": "cs_test_456"})

        self.assertFalse(response.context["payment_confirmed"])
        self.assertContains(response, "Платіж обробляється")
        self.assertIn("cart", self.client.session)

    def test_cancelled_payment_page(self):
        response = self.client.get(reverse("orders:payment_cancelled"))

        self.assertContains(response, "Оплату скасовано")
