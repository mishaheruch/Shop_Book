from django.test import TestCase
from django.utils import translation

from accounts.factories import UserFactory
from accounts.forms import RegisterForm


class RegisterFormTests(TestCase):
    def form_data(self, **overrides):
        data = {
            "username": "newreader", "first_name": "Нова", "last_name": "Читачка",
            "email": "reader@example.com", "phone": "+380501234567",
            "password1": "MyUniqueBookPass!827", "password2": "MyUniqueBookPass!827",
        }
        data.update(overrides)
        return data

    def test_valid_form(self):
        self.assertTrue(RegisterForm(data=self.form_data()).is_valid())

    def test_password_mismatch(self):
        form = RegisterForm(data=self.form_data(password2="Different!827"))

        self.assertFalse(form.is_valid())
        self.assertIn("password2", form.errors)

    def test_duplicate_username(self):
        UserFactory(username="newreader")

        form = RegisterForm(data=self.form_data())

        self.assertFalse(form.is_valid())
        self.assertIn("username", form.errors)

    def test_labels_are_translated(self):
        with translation.override("uk"):
            self.assertEqual(RegisterForm().fields["password1"].label, "Пароль")
        with translation.override("en"):
            self.assertEqual(RegisterForm().fields["password1"].label, "Password")
