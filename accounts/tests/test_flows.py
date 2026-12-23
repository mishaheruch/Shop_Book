from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.test import TestCase, tag
from django.urls import reverse

from accounts.factories import DEFAULT_PASSWORD, UserFactory

User = get_user_model()


@tag("integration")
class AccountFlowTests(TestCase):
    def test_registration_creates_customer_and_logs_them_in(self):
        response = self.client.post(
            reverse("accounts:register"),
            {
                "username": "newreader", "first_name": "Нова", "last_name": "Читачка",
                "email": "reader@example.com", "phone": "+380501234567",
                "password1": "MyUniqueBookPass!827", "password2": "MyUniqueBookPass!827",
            },
            follow=True,
        )

        user = User.objects.get(username="newreader")
        self.assertRedirects(response, reverse("catalog:home"))
        self.assertTrue(user.groups.filter(name="Customers").exists())
        self.assertEqual(int(self.client.session["_auth_user_id"]), user.pk)
        self.assertContains(response, "Реєстрація успішна")

    def test_login_and_logout(self):
        user = UserFactory()

        response = self.client.post(
            reverse("accounts:login"),
            {"username": user.username, "password": DEFAULT_PASSWORD},
        )
        self.assertRedirects(response, reverse("catalog:home"))
        self.assertEqual(int(self.client.session["_auth_user_id"]), user.pk)

        response = self.client.post(reverse("accounts:logout"))
        self.assertRedirects(response, reverse("catalog:home"))
        self.assertNotIn("_auth_user_id", self.client.session)

    def test_login_with_wrong_password(self):
        user = UserFactory()

        response = self.client.post(reverse("accounts:login"), {"username": user.username, "password": "wrong"})

        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.context["form"].errors)
        self.assertNotIn("_auth_user_id", self.client.session)

    def test_login_redirects_back_to_protected_page(self):
        user = UserFactory()
        my_orders_url = reverse("orders:my_orders")

        response = self.client.get(my_orders_url)
        self.assertIn(reverse("accounts:login"), response.url)

        response = self.client.post(
            response.url,
            {"username": user.username, "password": DEFAULT_PASSWORD, "next": my_orders_url},
        )
        self.assertRedirects(response, my_orders_url)


class ShopGroupsTests(TestCase):
    def test_groups_have_permissions_from_the_project_roles(self):
        customers = Group.objects.get(name="Customers")
        content_managers = Group.objects.get(name="ContentManagers")

        self.assertTrue(customers.permissions.filter(codename="view_book").exists())
        self.assertFalse(customers.permissions.filter(codename="add_book").exists())
        self.assertTrue(content_managers.permissions.filter(codename="add_book").exists())
        self.assertFalse(content_managers.permissions.filter(codename="delete_book").exists())
