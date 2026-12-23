import inspect

from django.test import TestCase
from django.urls import reverse

from accounts.factories import UserFactory
from orders import views
from orders.factories import OrderFactory, OrderItemFactory


class OrderStatusApiTests(TestCase):
    def setUp(self):
        self.user = UserFactory()
        self.order = OrderFactory(user=self.user)
        OrderItemFactory(order=self.order)
        self.order.recalculate_totals()
        self.url = reverse("orders:api_order_status", args=[self.order.pk])

    def test_view_is_async(self):
        self.assertTrue(inspect.iscoroutinefunction(views.order_status_api))

    def test_anonymous_user_gets_401(self):
        response = self.client.get(self.url)

        self.assertEqual(response.status_code, 401)

    def test_owner_gets_status(self):
        self.client.force_login(self.user)

        data = self.client.get(self.url).json()

        self.assertEqual(data["order_number"], str(self.order.order_number))
        self.assertEqual(data["status_display"], "Нове")
        self.assertEqual(data["items_count"], 1)
        self.assertEqual(data["total_amount"], "500.00")

    def test_other_user_gets_404(self):
        self.client.force_login(UserFactory())

        response = self.client.get(self.url)

        self.assertEqual(response.status_code, 404)
