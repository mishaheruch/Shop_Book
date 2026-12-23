import pytest
from django.contrib.auth import get_user_model
from django.urls import reverse

from catalog.models import Book
from orders.models import Order, PaymentMethod
from tests.factories import DEFAULT_PASSWORD, BookFactory, UserFactory

pytestmark = [pytest.mark.django_db, pytest.mark.integration]


def checkout_data(**overrides):
    data = {
        "customer_name": "Іван Петренко",
        "customer_phone": "+380501112233",
        "customer_email": "",
        "delivery_address": "Київ, вул. Хрещатик, 1",
        "delivery_method": "nova_poshta",
        "payment_method": PaymentMethod.CASH,
        "comment": "",
    }
    data.update(overrides)
    return data


def test_registration_logs_user_in_and_adds_to_customers(client):
    response = client.post(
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
        follow=True,
    )
    user = get_user_model().objects.get(username="newreader")
    assert response.redirect_chain[-1][0] == reverse("catalog:home")
    assert response.context["user"] == user
    assert user.groups.filter(name="Customers").exists()
    assert "Реєстрація успішна" in response.content.decode()


def test_login_then_logout(client):
    user = UserFactory()
    response = client.post(
        reverse("accounts:login"),
        {"username": user.username, "password": DEFAULT_PASSWORD},
    )
    assert response.status_code == 302
    assert client.session["_auth_user_id"] == str(user.pk)

    client.post(reverse("accounts:logout"))
    assert "_auth_user_id" not in client.session


def test_login_with_wrong_password_stays_on_page(client):
    user = UserFactory()
    response = client.post(
        reverse("accounts:login"),
        {"username": user.username, "password": "wrong"},
    )
    assert response.status_code == 200
    assert response.context["form"].errors
    assert "_auth_user_id" not in client.session


def test_browse_from_categories_to_book_detail(client, book):
    home = client.get(reverse("catalog:home"))
    assert book.category.name in home.content.decode()

    category_page = client.get(reverse("catalog:category_books", args=[book.category.slug]))
    assert book in category_page.context["books"]

    detail = client.get(book.get_absolute_url())
    assert detail.status_code == 200
    assert "Додати в кошик" in detail.content.decode()


def test_add_to_cart_and_view_total(client, book):
    response = client.post(reverse("orders:cart_add", args=[book.pk]), {"quantity": 2}, follow=True)
    assert response.redirect_chain[-1][0] == reverse("orders:cart")
    assert response.context["items"][0]["quantity"] == 2
    assert str(response.context["total"]) == "600.00"
    assert "Товар додано до кошика." in response.content.decode()


def test_update_cart_quantity(client, book):
    client.post(reverse("orders:cart_add", args=[book.pk]))
    client.post(reverse("orders:cart_update", args=[book.pk]), {"quantity": 4})
    response = client.get(reverse("orders:cart"))
    assert response.context["items"][0]["quantity"] == 4


def test_remove_item_from_cart(client, book):
    client.post(reverse("orders:cart_add", args=[book.pk]))
    client.post(reverse("orders:cart_update", args=[book.pk]), {"action": "remove"})
    response = client.get(reverse("orders:cart"))
    assert response.context["items"] == []
    assert "Ваш кошик порожній." in response.content.decode()


def test_add_zero_quantity_shows_error(client, book):
    response = client.post(reverse("orders:cart_add", args=[book.pk]), {"quantity": 0}, follow=True)
    assert response.redirect_chain[-1][0] == book.get_absolute_url()
    assert "Кількість має бути більшою за нуль." in response.content.decode()
    assert "cart" not in client.session


def test_checkout_with_empty_cart_redirects_to_cart(client, db):
    response = client.get(reverse("orders:checkout"), follow=True)
    assert response.redirect_chain[-1][0] == reverse("orders:cart")
    assert [str(m) for m in response.context["messages"]] == ["Кошик порожній."]


def test_anonymous_cash_checkout_creates_order(client, book):
    client.post(reverse("orders:cart_add", args=[book.pk]), {"quantity": 2})

    response = client.post(reverse("orders:checkout"), checkout_data())

    order = Order.objects.get()
    assert response.status_code == 302
    assert response.url == reverse("orders:order_success", args=[order.pk])
    assert order.user is None
    assert order.total_quantity == 2
    assert str(order.total_amount) == "600.00"
    assert order.items.get().product == book
    assert "cart" not in client.session

    success = client.get(response.url)
    assert str(order.order_number) in success.content.decode()


def test_logged_in_checkout_appears_in_my_orders(auth_client, user, book):
    auth_client.post(reverse("orders:cart_add", args=[book.pk]))
    auth_client.post(reverse("orders:checkout"), checkout_data())

    order = Order.objects.get()
    assert order.user == user

    response = auth_client.get(reverse("orders:my_orders"))
    assert list(response.context["orders"]) == [order]
    assert book.title in response.content.decode()


def test_checkout_fails_when_quantity_exceeds_stock(client, book):
    client.post(reverse("orders:cart_add", args=[book.pk]), {"quantity": book.stock + 1})

    response = client.post(reverse("orders:checkout"), checkout_data())

    assert response.status_code == 200
    assert "недостатній запас" in response.content.decode()
    assert not Order.objects.exists()


def test_checkout_fails_when_book_sold_out(client, book):
    client.post(reverse("orders:cart_add", args=[book.pk]))
    Book.objects.filter(pk=book.pk).update(stock=0)

    response = client.post(reverse("orders:checkout"), checkout_data())

    assert "Деякі товари більше недоступні" in response.content.decode()
    assert not Order.objects.exists()


def test_checkout_sends_confirmation_email(client, book, mailoutbox, django_capture_on_commit_callbacks):
    client.post(reverse("orders:cart_add", args=[book.pk]))

    with django_capture_on_commit_callbacks(execute=True):
        client.post(reverse("orders:checkout"), checkout_data(customer_email="ivan@example.com"))

    order = Order.objects.get()
    assert len(mailoutbox) == 1
    assert mailoutbox[0].to == ["ivan@example.com"]
    assert str(order.order_number) in mailoutbox[0].subject
    assert book.title in mailoutbox[0].body


def test_content_manager_creates_edits_and_deletes_book(manager_client, category):
    response = manager_client.post(
        reverse("catalog:book_create"),
        {
            "title": "Нова книга",
            "author": "Автор",
            "category": category.pk,
            "price": "120.00",
            "description": "Опис",
            "stock": 4,
        },
        follow=True,
    )
    book = Book.objects.get(title="Нова книга")
    assert "Книгу «Нова книга» додано до каталогу." in response.content.decode()

    manager_client.post(
        reverse("catalog:book_update", args=[book.pk]),
        {
            "title": "Оновлена книга",
            "author": "Автор",
            "category": category.pk,
            "price": "150.00",
            "description": "Опис",
            "stock": 4,
        },
    )
    book.refresh_from_db()
    assert book.title == "Оновлена книга"

    response = manager_client.post(reverse("catalog:book_delete", args=[book.pk]), follow=True)
    assert not Book.objects.filter(pk=book.pk).exists()
    assert "Книгу «Оновлена книга» видалено." in response.content.decode()


def test_order_status_api_after_checkout(auth_client, book):
    auth_client.post(reverse("orders:cart_add", args=[book.pk]))
    auth_client.post(reverse("orders:checkout"), checkout_data())
    order = Order.objects.get()

    data = auth_client.get(reverse("orders:api_order_status", args=[order.pk])).json()

    assert data["status"] == "new"
    assert data["payment_status"] == "pending"
    assert data["items_count"] == 1
