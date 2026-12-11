from django.contrib.auth.forms import UserCreationForm
from django import forms

from .models import CustomUser


class RegisterForm(UserCreationForm):
    class Meta(UserCreationForm.Meta):
        model = CustomUser
        fields = ("username", "first_name", "last_name", "email", "phone")
        labels = {
            "username": "Ім'я користувача",
            "first_name": "Ім'я",
            "last_name": "Прізвище",
            "email": "Електронна пошта",
            "phone": "Телефон",
        }
        widgets = {
            "username": forms.TextInput(attrs={"class": "form-control"}),
            "first_name": forms.TextInput(attrs={"class": "form-control"}),
            "last_name": forms.TextInput(attrs={"class": "form-control"}),
            "email": forms.EmailInput(attrs={"class": "form-control"}),
            "phone": forms.TextInput(attrs={"class": "form-control"}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field_name in ("password1", "password2"):
            self.fields[field_name].widget.attrs["class"] = "form-control"
            self.fields[field_name].label = (
                "Пароль" if field_name == "password1" else "Підтвердження пароля"
            )
