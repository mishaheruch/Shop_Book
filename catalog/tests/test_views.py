from decimal import Decimal

from django.test import TestCase
from django.urls import reverse

from accounts.factories import ContentManagerFactory, SuperUserFactory, UserFactory
from catalog.factories import BookFactory, CategoryFactory
from catalog.models import Book


class BookListViewTests(TestCase):
    def setUp(self):
        self.fantasy = CategoryFactory(name="Фантастика", slug="fantasy")
        self.classic = CategoryFactory(name="Класика", slug="classic")

        self.dune = BookFactory(title="Дюна", author="Френк Герберт", category=self.fantasy)
        self.solaris = BookFactory(title="Солярис", author="Станіслав Лем", category=self.fantasy)
        self.kobzar = BookFactory(title="Кобзар", author="Тарас Шевченко", category=self.classic)

    def test_book_list_shows_all_books(self):
        response = self.client.get(reverse("catalog:book_list"))

        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, "catalog/book_list.html")
        self.assertContains(response, "Дюна")
        self.assertContains(response, "Кобзар")

    def test_book_list_is_paginated(self):
        BookFactory.create_batch(5)

        response = self.client.get(reverse("catalog:book_list"))

        self.assertTrue(response.context["is_paginated"])
        self.assertEqual(len(response.context["books"]), 5)

    def test_search_by_title(self):
        response = self.client.get(reverse("catalog:book_list"), {"q": "Дюн"})

        books = list(response.context["books"])
        self.assertEqual(books, [self.dune])
        self.assertEqual(response.context["search_query"], "Дюн")

    def test_filter_by_author(self):
        response = self.client.get(reverse("catalog:book_list"), {"author": "Станіслав Лем"})

        self.assertEqual(list(response.context["books"]), [self.solaris])

    def test_book_detail(self):
        response = self.client.get(self.dune.get_absolute_url())

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Фантастика")
        self.assertContains(response, "Додати в кошик")

    def test_book_detail_missing_book_returns_404(self):
        response = self.client.get(reverse("catalog:book_detail", args=[999]))

        self.assertEqual(response.status_code, 404)
        self.assertTemplateUsed(response, "errors/404.html")

    def test_out_of_stock_book_has_no_add_to_cart_button(self):
        book = BookFactory(stock=0)

        response = self.client.get(book.get_absolute_url())

        self.assertContains(response, "Немає в наявності")
        self.assertNotContains(response, "Додати в кошик")


class CategoryViewsTests(TestCase):
    def setUp(self):
        self.fantasy = CategoryFactory(name="Фантастика", slug="fantasy")
        self.classic = CategoryFactory(name="Класика", slug="classic")
        self.empty = CategoryFactory(name="Порожня", slug="empty")

        self.dune = BookFactory(title="Дюна", category=self.fantasy)
        self.kobzar = BookFactory(title="Кобзар", category=self.classic)

    def test_home_shows_only_categories_with_books(self):
        response = self.client.get(reverse("catalog:home"))

        categories = list(response.context["categories"])
        self.assertIn(self.fantasy, categories)
        self.assertIn(self.classic, categories)
        self.assertNotIn(self.empty, categories)

    def test_category_page_shows_only_books_of_selected_category(self):
        response = self.client.get(reverse("catalog:category_books", kwargs={"slug": "fantasy"}))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Дюна")
        self.assertNotContains(response, "Кобзар")
        self.assertEqual(response.context["category"], self.fantasy)

    def test_unknown_category_returns_404(self):
        response = self.client.get(reverse("catalog:category_books", kwargs={"slug": "missing"}))

        self.assertEqual(response.status_code, 404)


class BookPermissionsTests(TestCase):
    def setUp(self):
        self.category = CategoryFactory()
        self.book = BookFactory(title="Дюна", price=Decimal("300.00"), category=self.category)

        self.user = UserFactory()
        self.manager = ContentManagerFactory()
        self.superuser = SuperUserFactory()

        self.create_url = reverse("catalog:book_create")
        self.update_url = reverse("catalog:book_update", kwargs={"pk": self.book.pk})
        self.delete_url = reverse("catalog:book_delete", kwargs={"pk": self.book.pk})

    def book_data(self):
        return {
            "title": "Нова книга", "author": "Новий автор", "category": self.category.pk,
            "price": "450.00", "description": "Новий опис", "stock": 7,
        }

    def test_anonymous_user_is_redirected_to_login(self):
        response = self.client.post(self.create_url, self.book_data())

        self.assertEqual(response.status_code, 302)
        self.assertIn(reverse("accounts:login"), response.url)
        self.assertEqual(Book.objects.count(), 1)

    def test_anonymous_user_cannot_delete_book(self):
        response = self.client.post(self.delete_url)

        self.assertEqual(response.status_code, 302)
        self.assertTrue(Book.objects.filter(pk=self.book.pk).exists())

    def test_regular_user_cannot_create_book(self):
        self.client.force_login(self.user)

        response = self.client.post(self.create_url, self.book_data())

        self.assertEqual(response.status_code, 403)
        self.assertEqual(Book.objects.count(), 1)

    def test_regular_user_cannot_update_book(self):
        self.client.force_login(self.user)

        response = self.client.post(self.update_url, self.book_data())

        self.assertEqual(response.status_code, 403)
        self.book.refresh_from_db()
        self.assertEqual(self.book.title, "Дюна")

    def test_regular_user_cannot_delete_book(self):
        self.client.force_login(self.user)

        response = self.client.post(self.delete_url)

        self.assertEqual(response.status_code, 403)
        self.assertTrue(Book.objects.filter(pk=self.book.pk).exists())

    def test_content_manager_can_create_book(self):
        self.client.force_login(self.manager)

        response = self.client.post(self.create_url, self.book_data())

        self.assertRedirects(response, reverse("catalog:book_list"))
        self.assertTrue(Book.objects.filter(title="Нова книга").exists())

    def test_superuser_can_update_book(self):
        self.client.force_login(self.superuser)

        response = self.client.post(self.update_url, self.book_data())

        self.assertEqual(response.status_code, 302)
        self.book.refresh_from_db()
        self.assertEqual(self.book.title, "Нова книга")
        self.assertEqual(self.book.price, Decimal("450.00"))

    def test_superuser_can_delete_book(self):
        self.client.force_login(self.superuser)

        response = self.client.post(self.delete_url)

        self.assertEqual(response.status_code, 302)
        self.assertFalse(Book.objects.filter(pk=self.book.pk).exists())
