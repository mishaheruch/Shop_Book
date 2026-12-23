from django import forms
from django.utils.translation import gettext_lazy as _

from .models import PaymentMethod, DeliveryMethod


class CheckoutForm(forms.Form):
    customer_name = forms.CharField(
        label=_("Ваше ім'я"), max_length=150,
        widget=forms.TextInput(attrs={
            "class": "form-control",
            "placeholder": _("Введіть ваше ім'я"),
        }),
    )
    customer_phone = forms.CharField(
        label=_("Номер телефону"), max_length=30,
        widget=forms.TextInput(attrs={
            "class": "form-control",
            "placeholder": "+380...",
        }),
    )
    customer_email = forms.EmailField(
        label=_("Електронна пошта"), required=False,
        widget=forms.EmailInput(attrs={
            "class": "form-control",
            "placeholder": "example@email.com",
        }),
    )
    delivery_address = forms.CharField(
        label=_("Адреса доставки"), max_length=500, required=False,
        widget=forms.TextInput(attrs={
            "class": "form-control",
            "placeholder": _("Введіть адресу доставки"),
        }),
    )
    delivery_method = forms.ChoiceField(
        label=_("Спосіб доставки"), choices=DeliveryMethod.choices,
        widget=forms.Select(attrs={
            "class": "form-select",
        }),
    )
    payment_method = forms.ChoiceField(
        label=_("Спосіб оплати"), choices=PaymentMethod.choices,
        widget=forms.Select(attrs={
            "class": "form-select",
        }),
    )
    comment = forms.CharField(
        label=_("Коментар до замовлення"), required=False,
        widget=forms.Textarea(attrs={
            "class": "form-control",
            "rows": 3,
            "placeholder": _("Додаткові побажання до замовлення"),
        }),
    )
