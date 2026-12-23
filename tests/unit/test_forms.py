import pytest
from django.utils import translation

from accounts.forms import RegisterForm
from catalog.forms import BookForm
from orders.forms import CheckoutForm
from tests.factories import CategoryFactory, UserFactory

pytestmark = pytest.mark.django_db


def book_data(**overrides):
    data = {
        "title": "Тіні забутих предків",
        "author": "Михайло Коцюбинський",
        "category": CategoryFactory().pk,
        "price": "199.99",
        "description": "Повість",
        "stock": 3,
    }
    data.update(overrides)
    return data


def checkout_data(**overrides):
    data = {
        "customer_name": "Іван",
        "customer_phone": "+380501112233",
        "customer_email": "ivan@example.com",
        "delivery_address": "Київ",
        "delivery_method": "nova_poshta",
        "payment_method": "cash",
        "comment": "",
    }
    data.update(overrides)
    return data


def register_data(**overrides):
    data = {
        "username": "newreader",
        "first_name": "Нова",
        "last_name": "Читачка",
        "email": "reader@example.com",
        "phone": "+380501234567",
        "password1": "MyUniqueBookPass!827",
        "password2": "MyUniqueBookPass!827",
    }
    data.update(overrides)
    return data


def test_book_form_valid():
    form = BookForm(data=book_data())
    assert form.is_valid(), form.errors
    book = form.save()
    assert book.pk and book.title == "Тіні забутих предків"


def test_book_form_rejects_zero_price():
    form = BookForm(data=book_data(price="0"))
    assert not form.is_valid()
    assert "price" in form.errors


def test_book_form_requires_title():
    form = BookForm(data=book_data(title=""))
    assert not form.is_valid()
    assert "title" in form.errors


def test_book_form_rejects_negative_stock():
    form = BookForm(data=book_data(stock=-1))
    assert not form.is_valid()
    assert "stock" in form.errors


def test_checkout_form_valid():
    form = CheckoutForm(data=checkout_data())
    assert form.is_valid(), form.errors


def test_checkout_form_requires_name_and_phone():
    form = CheckoutForm(data=checkout_data(customer_name="", customer_phone=""))
    assert not form.is_valid()
    assert {"customer_name", "customer_phone"} <= set(form.errors)


def test_checkout_form_rejects_invalid_email():
    form = CheckoutForm(data=checkout_data(customer_email="not-an-email"))
    assert not form.is_valid()
    assert "customer_email" in form.errors


def test_checkout_form_rejects_unknown_delivery_method():
    form = CheckoutForm(data=checkout_data(delivery_method="drone"))
    assert not form.is_valid()
    assert "delivery_method" in form.errors


def test_register_form_valid():
    form = RegisterForm(data=register_data())
    assert form.is_valid(), form.errors


def test_register_form_password_mismatch():
    form = RegisterForm(data=register_data(password2="Different!827"))
    assert not form.is_valid()
    assert "password2" in form.errors


def test_register_form_duplicate_username():
    UserFactory(username="newreader")
    form = RegisterForm(data=register_data())
    assert not form.is_valid()
    assert "username" in form.errors


@pytest.mark.parametrize(
    ("language", "label"),
    [("uk", "Пароль"), ("en", "Password")],
)
def test_register_form_labels_are_translated(language, label):
    with translation.override(language):
        form = RegisterForm()
        assert str(form.fields["password1"].label) == label
