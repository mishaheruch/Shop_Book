from decimal import Decimal

from django.test import TestCase
from django.urls import reverse

from accounts.factories import UserFactory
from catalog.factories import BookFactory, CategoryFactory
from orders.factories import OrderFactory
from orders.models import DeliveryMethod, Order, PaymentMethod, Status


class OrdersViewsTests(TestCase):
    def setUp(self):
        self.category = CategoryFactory(name="Фантастика")
        self.book = BookFactory(title="Дюна", price=Decimal("300.00"), stock=5, category=self.category)
        self.second_book = BookFactory(title="Солярис", price=Decimal("150.00"), stock=5, category=self.category)
        self.unavailable_book = BookFactory(title="Кобзар", price=Decimal("200.00"), stock=0, category=self.category)

    def add_to_cart(self, product_id, quantity):
        session = self.client.session
        session["cart"] = {str(product_id): quantity}
        session.save()

    def checkout_data(self):
        return {
            "customer_name": "Іван Петренко", "customer_phone": "+380501234567",
            "customer_email": "", "delivery_address": "м. Київ",
            "delivery_method": DeliveryMethod.PICKUP.value,
            "payment_method": PaymentMethod.CASH.value, "comment": "Тестове замовлення",
        }

    def test_add_product_to_cart(self):
        response = self.client.post(reverse("orders:cart_add", args=[self.book.pk]), {"quantity": 2})

        self.assertRedirects(response, reverse("orders:cart"))
        self.assertEqual(self.client.session["cart"][str(self.book.pk)], 2)

    def test_add_unavailable_product_to_cart_returns_404(self):
        response = self.client.post(reverse("orders:cart_add", args=[self.unavailable_book.pk]), {"quantity": 1})

        self.assertEqual(response.status_code, 404)

    def test_add_to_cart_requires_post(self):
        response = self.client.get(reverse("orders:cart_add", args=[self.book.pk]))

        self.assertEqual(response.status_code, 405)

    def test_add_zero_quantity_shows_error(self):
        response = self.client.post(reverse("orders:cart_add", args=[self.book.pk]), {"quantity": 0}, follow=True)

        self.assertRedirects(response, self.book.get_absolute_url())
        self.assertContains(response, "Кількість має бути більшою за нуль.")
        self.assertNotIn("cart", self.client.session)

    def test_update_product_quantity_in_cart(self):
        self.add_to_cart(self.book.pk, 1)

        response = self.client.post(reverse("orders:cart_update", args=[self.book.pk]), {"quantity": 3})

        self.assertRedirects(response, reverse("orders:cart"))
        self.assertEqual(self.client.session["cart"][str(self.book.pk)], 3)

    def test_remove_product_from_cart(self):
        self.add_to_cart(self.book.pk, 2)

        response = self.client.post(reverse("orders:cart_update", args=[self.book.pk]), {"action": "remove"})

        self.assertRedirects(response, reverse("orders:cart"))
        self.assertNotIn(str(self.book.pk), self.client.session["cart"])

    def test_cart_total(self):
        session = self.client.session
        session["cart"] = {str(self.book.pk): 2, str(self.second_book.pk): 3}
        session.save()

        response = self.client.get(reverse("orders:cart"))

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context["total"], self.book.price * 2 + self.second_book.price * 3)

    def test_checkout_with_empty_cart_redirects(self):
        response = self.client.get(reverse("orders:checkout"))

        self.assertRedirects(response, reverse("orders:cart"))

    def test_checkout_creates_order_and_order_items(self):
        self.add_to_cart(self.book.pk, 2)

        response = self.client.post(reverse("orders:checkout"), self.checkout_data())

        order = Order.objects.get()
        self.assertRedirects(response, reverse("orders:order_success", args=[order.pk]))
        self.assertEqual(order.customer_name, "Іван Петренко")
        self.assertEqual(order.status, Status.NEW)

        order_item = order.items.get()
        self.assertEqual(order_item.product, self.book)
        self.assertEqual(order_item.quantity, 2)
        self.assertEqual(order_item.unit_price, self.book.price)
        self.assertEqual(order.total_quantity, 2)
        self.assertEqual(order.total_amount, self.book.price * 2)
        self.assertNotIn("cart", self.client.session)

    def test_checkout_rejects_unavailable_product(self):
        self.add_to_cart(self.unavailable_book.pk, 1)

        response = self.client.post(reverse("orders:checkout"), self.checkout_data())

        self.assertEqual(response.status_code, 200)
        self.assertEqual(Order.objects.count(), 0)
        self.assertIn(str(self.unavailable_book.pk), self.client.session["cart"])
        self.assertTrue(response.context["form"].non_field_errors())

    def test_checkout_rejects_quantity_above_stock(self):
        self.add_to_cart(self.book.pk, self.book.stock + 1)

        response = self.client.post(reverse("orders:checkout"), self.checkout_data())

        self.assertContains(response, "недостатній запас")
        self.assertEqual(Order.objects.count(), 0)

    def test_user_sees_only_own_orders(self):
        user = UserFactory(username="ivan")
        own_order = OrderFactory(user=user)
        other_order = OrderFactory(user=UserFactory(username="petro"))

        self.client.force_login(user)
        response = self.client.get(reverse("orders:my_orders"))

        self.assertEqual(response.status_code, 200)
        orders = list(response.context["orders"])
        self.assertIn(own_order, orders)
        self.assertNotIn(other_order, orders)

    def test_anonymous_user_cannot_view_my_orders(self):
        response = self.client.get(reverse("orders:my_orders"))

        self.assertEqual(response.status_code, 302)
        self.assertIn(reverse("accounts:login"), response.url)


class OrderSuccessAccessTests(TestCase):
    def setUp(self):
        self.owner = UserFactory()
        self.order = OrderFactory(user=self.owner)
        self.url = reverse("orders:order_success", args=[self.order.pk])

    def test_owner_can_view_order(self):
        self.client.force_login(self.owner)

        response = self.client.get(self.url)

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, str(self.order.order_number))

    def test_other_user_cannot_view_order(self):
        self.client.force_login(UserFactory())

        response = self.client.get(self.url)

        self.assertEqual(response.status_code, 404)

    def test_anonymous_user_cannot_view_order_by_id(self):
        response = self.client.get(self.url)

        self.assertEqual(response.status_code, 404)

    def test_guest_can_view_order_from_own_session(self):
        guest_order = OrderFactory(user=None)
        session = self.client.session
        session["recent_orders"] = [guest_order.pk]
        session.save()

        response = self.client.get(reverse("orders:order_success", args=[guest_order.pk]))

        self.assertEqual(response.status_code, 200)
