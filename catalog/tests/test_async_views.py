import inspect
from decimal import Decimal

from django.test import TestCase
from django.urls import reverse

from catalog import views
from catalog.factories import BookFactory, CategoryFactory


class CatalogAsyncViewsTests(TestCase):
    def setUp(self):
        self.category = CategoryFactory(name="Фантастика")
        self.dune = BookFactory(
            title="Дюна", author="Френк Герберт", price=Decimal("100.00"),
            stock=2, category=self.category,
        )
        self.solaris = BookFactory(
            title="Солярис", author="Станіслав Лем", price=Decimal("300.00"),
            stock=0, category=self.category,
        )

    def test_views_are_async(self):
        for view in (views.book_list_api, views.book_detail_api, views.catalog_stats_api):
            self.assertTrue(inspect.iscoroutinefunction(view), view.__name__)

    def test_book_list_api(self):
        response = self.client.get(reverse("catalog:api_book_list"))

        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertEqual(data["count"], 2)
        self.assertEqual(data["results"][0]["title"], "Дюна")
        self.assertEqual(data["results"][0]["category"], "Фантастика")

    def test_book_list_api_search(self):
        response = self.client.get(reverse("catalog:api_book_list"), {"q": "Лем"})

        titles = [book["title"] for book in response.json()["results"]]
        self.assertEqual(titles, ["Солярис"])

    def test_book_detail_api(self):
        response = self.client.get(reverse("catalog:api_book_detail", args=[self.dune.pk]))

        self.assertEqual(response.json()["price"], "100.00")

    def test_book_detail_api_not_found(self):
        response = self.client.get(reverse("catalog:api_book_detail", args=[999]))

        self.assertEqual(response.status_code, 404)
        self.assertEqual(response.json(), {"error": "Книгу не знайдено."})

    def test_catalog_stats_api(self):
        response = self.client.get(reverse("catalog:api_stats"))

        self.assertEqual(response.json(), {
            "books": 2, "in_stock": 1, "categories": 1,
            "total_stock": 2, "avg_price": "200.00",
        })
