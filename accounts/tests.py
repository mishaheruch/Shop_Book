from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.test import TestCase
from django.urls import reverse


class AccountFlowTests(TestCase):
    def test_registration_creates_customer_and_logs_them_in(self):
        response = self.client.post(
            reverse("accounts:register"),
            {
                "username": "newreader",
                "first_name": "Нова",
                "last_name": "Читачка",
                "email": "reader@example.com",
                "phone": "+380501234567",
                "password1": "MyUniqueBookPass!827",
                "password2": "MyUniqueBookPass!827",
            },
        )

        self.assertRedirects(response, reverse("catalog:home"))
        user = get_user_model().objects.get(username="newreader")
        self.assertTrue(user.check_password("MyUniqueBookPass!827"))
        self.assertTrue(user.groups.filter(name="Customers").exists())
        self.assertEqual(int(self.client.session["_auth_user_id"]), user.pk)

    def test_login_and_post_logout(self):
        user = get_user_model().objects.create_user(
            username="reader",
            password="AnotherUniquePass!827",
        )

        response = self.client.post(
            reverse("accounts:login"),
            {"username": user.username, "password": "AnotherUniquePass!827"},
        )
        self.assertRedirects(response, reverse("catalog:home"))
        self.assertTrue(self.client.session.get("_auth_user_id"))

        response = self.client.post(reverse("accounts:logout"))
        self.assertRedirects(response, reverse("catalog:home"))
        self.assertNotIn("_auth_user_id", self.client.session)

    def test_groups_have_permissions_from_the_project_roles(self):
        customers = Group.objects.get(name="Customers")
        content_managers = Group.objects.get(name="ContentManagers")

        self.assertTrue(customers.permissions.filter(codename="view_book").exists())
        self.assertFalse(customers.permissions.filter(codename="add_book").exists())
        self.assertTrue(content_managers.permissions.filter(codename="add_book").exists())
        self.assertTrue(content_managers.permissions.filter(codename="change_book").exists())
        self.assertFalse(content_managers.permissions.filter(codename="delete_book").exists())
