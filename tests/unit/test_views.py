from decimal import Decimal
from unittest import mock

import pytest
from django.test import RequestFactory
from django.urls import reverse

from catalog.models import Book
from orders import signals
from orders.views import create_stripe_checkout_session
from tests.factories import BookFactory, CategoryFactory, OrderFactory, OrderItemFactory, UserFactory

pytestmark = pytest.mark.django_db


def test_book_list_view_ok(client, book):
    response = client.get(reverse("catalog:book_list"))
    assert response.status_code == 200
    assert book in response.context["books"]
    assert "catalog/book_list.html" in [t.name for t in response.templates]


def test_book_list_is_paginated(client):
    BookFactory.create_batch(7)
    response = client.get(reverse("catalog:book_list"))
    assert response.context["is_paginated"]
    assert len(response.context["books"]) == 5


def test_book_list_search_by_title(client):
    BookFactory(title="Енеїда")
    BookFactory(title="Кайдашева сім'я")
    response = client.get(reverse("catalog:book_list"), {"q": "Енеї"})
    assert [b.title for b in response.context["books"]] == ["Енеїда"]
    assert response.context["search_query"] == "Енеї"


def test_book_list_filter_by_author(client):
    BookFactory(author="Іван Франко")
    BookFactory(author="Леся Українка")
    response = client.get(reverse("catalog:book_list"), {"author": "Леся Українка"})
    assert [b.author for b in response.context["books"]] == ["Леся Українка"]


def test_book_detail_404_for_missing_book(client):
    response = client.get(reverse("catalog:book_detail", args=[999]))
    assert response.status_code == 404
    assert "errors/404.html" in [t.name for t in response.templates]


def test_book_create_redirects_anonymous_to_login(client):
    response = client.get(reverse("catalog:book_create"))
    assert response.status_code == 302
    assert reverse("accounts:login") in response.url


def test_book_create_forbidden_without_permission(auth_client):
    response = auth_client.get(reverse("catalog:book_create"))
    assert response.status_code == 403


def test_category_list_shows_only_categories_with_books(client, book):
    CategoryFactory(name="Порожня")
    response = client.get(reverse("catalog:home"))
    assert list(response.context["categories"]) == [book.category]


def test_category_books_unknown_slug_404(client):
    response = client.get(reverse("catalog:category_books", args=["missing"]))
    assert response.status_code == 404


def test_my_orders_requires_login(client):
    response = client.get(reverse("orders:my_orders"))
    assert response.status_code == 302
    assert reverse("accounts:login") in response.url


def test_cart_add_requires_post(client, book):
    response = client.get(reverse("orders:cart_add", args=[book.pk]))
    assert response.status_code == 405


def test_cart_add_out_of_stock_book_404(client):
    book = BookFactory(stock=0)
    response = client.post(reverse("orders:cart_add", args=[book.pk]))
    assert response.status_code == 404


def test_create_stripe_checkout_session_builds_line_items(stripe_session):
    order = OrderFactory(customer_email="buyer@example.com")
    OrderItemFactory(order=order, product=BookFactory(title="Дюна"), quantity=2, unit_price=Decimal("199.99"))
    request = RequestFactory().get("/")

    with mock.patch("orders.views.stripe.checkout.Session.create", return_value=stripe_session) as create:
        url = create_stripe_checkout_session(request, order)

    assert url == stripe_session.url
    kwargs = create.call_args.kwargs
    assert kwargs["line_items"][0]["price_data"]["unit_amount"] == 19999
    assert kwargs["line_items"][0]["quantity"] == 2
    assert kwargs["metadata"]["order_id"] == str(order.pk)
    assert kwargs["customer_email"] == "buyer@example.com"
    order.refresh_from_db()
    assert order.stripe_checkout_session_id == stripe_session.id


def test_create_stripe_checkout_session_without_key(settings):
    settings.STRIPE_SECRET_KEY = ""
    with pytest.raises(ValueError):
        create_stripe_checkout_session(RequestFactory().get("/"), OrderFactory())


def test_send_order_email_sends_message(mailoutbox):
    order = OrderFactory(customer_name="Олена", customer_email="olena@example.com")
    OrderItemFactory(order=order, product=BookFactory(title="Дюна"), quantity=1, unit_price=Decimal("300"))
    order.recalculate_totals()

    signals.send_order_email(order.pk)

    assert len(mailoutbox) == 1
    message = mailoutbox[0]
    assert message.to == ["olena@example.com"]
    assert str(order.order_number) in message.subject
    assert "Вітаємо, Олена!" in message.body
    assert "Дюна" in message.body


def test_send_order_email_handles_smtp_failure(mailoutbox):
    order = OrderFactory(customer_email="olena@example.com")
    with mock.patch("orders.signals.send_mail", side_effect=ConnectionError("smtp down")) as send, \
            mock.patch.object(signals.logger, "exception") as log:
        signals.send_order_email(order.pk)
    send.assert_called_once()
    log.assert_called_once()
    assert mailoutbox == []


def test_send_order_email_skips_without_smtp_password(settings, mailoutbox):
    settings.EMAIL_BACKEND = "django.core.mail.backends.smtp.EmailBackend"
    settings.EMAIL_HOST_PASSWORD = ""
    order = OrderFactory(customer_email="olena@example.com")
    with mock.patch("orders.signals.send_mail") as send:
        signals.send_order_email(order.pk)
    send.assert_not_called()


def test_send_order_email_for_missing_order_does_nothing(mailoutbox):
    signals.send_order_email(123456)
    assert mailoutbox == []


def test_order_signal_schedules_email_only_with_email(django_capture_on_commit_callbacks):
    with django_capture_on_commit_callbacks() as callbacks:
        OrderFactory(customer_email="")
    assert callbacks == []

    with django_capture_on_commit_callbacks() as callbacks:
        OrderFactory(customer_email="a@example.com")
    assert len(callbacks) == 1
