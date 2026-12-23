import inspect

import pytest
from django.urls import reverse

from catalog import views as catalog_views
from orders import views as order_views
from tests.factories import BookFactory, CategoryFactory, OrderFactory, OrderItemFactory, UserFactory

pytestmark = pytest.mark.django_db


@pytest.mark.parametrize(
    "view",
    [
        catalog_views.book_list_api,
        catalog_views.book_detail_api,
        catalog_views.catalog_stats_api,
        order_views.order_status_api,
    ],
)
def test_views_are_coroutines(view):
    assert inspect.iscoroutinefunction(view)


def test_book_list_api_returns_books(client, book):
    response = client.get(reverse("catalog:api_book_list"))
    assert response.status_code == 200
    data = response.json()
    assert data["count"] == 1
    assert data["results"][0] == {
        "id": book.pk,
        "title": "Дюна",
        "author": "Френк Герберт",
        "price": "300.00",
        "stock": 5,
        "category": "Фантастика",
        "url": book.get_absolute_url(),
    }


def test_book_list_api_search(client):
    BookFactory(title="Дюна", author="Герберт")
    BookFactory(title="Солярис", author="Лем")
    response = client.get(reverse("catalog:api_book_list"), {"q": "Лем"})
    assert [b["title"] for b in response.json()["results"]] == ["Солярис"]


def test_book_detail_api(client, book):
    response = client.get(reverse("catalog:api_book_detail", args=[book.pk]))
    assert response.status_code == 200
    assert response.json()["title"] == "Дюна"


def test_book_detail_api_not_found(client):
    response = client.get(reverse("catalog:api_book_detail", args=[999]))
    assert response.status_code == 404
    assert response.json() == {"error": "Книгу не знайдено."}


def test_catalog_stats_api(client):
    category = CategoryFactory()
    BookFactory(category=category, price="100.00", stock=2)
    BookFactory(category=category, price="300.00", stock=0)
    response = client.get(reverse("catalog:api_stats"))
    assert response.json() == {
        "books": 2,
        "in_stock": 1,
        "categories": 1,
        "total_stock": 2,
        "avg_price": "200.00",
    }


def test_catalog_stats_api_empty(client, db):
    data = client.get(reverse("catalog:api_stats")).json()
    assert data["books"] == 0
    assert data["avg_price"] is None


def test_order_status_api_requires_auth(client):
    order = OrderFactory()
    response = client.get(reverse("orders:api_order_status", args=[order.pk]))
    assert response.status_code == 401


def test_order_status_api_returns_own_order(auth_client, user):
    order = OrderFactory(user=user)
    OrderItemFactory(order=order, quantity=2)
    order.recalculate_totals()

    response = auth_client.get(reverse("orders:api_order_status", args=[order.pk]))

    assert response.status_code == 200
    data = response.json()
    assert data["order_number"] == str(order.order_number)
    assert data["status_display"] == "Нове"
    assert data["items_count"] == 1
    assert data["total_amount"] == "500.00"


def test_order_status_api_hides_foreign_order(auth_client):
    order = OrderFactory(user=UserFactory())
    response = auth_client.get(reverse("orders:api_order_status", args=[order.pk]))
    assert response.status_code == 404
