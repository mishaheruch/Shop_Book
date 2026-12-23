from decimal import Decimal

from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.test import TestCase
from django.utils import translation

from catalog.factories import BookFactory, CategoryFactory
from catalog.models import Book, Category


class CategoryModelTests(TestCase):
    def test_create_category(self):
        category = Category.objects.create(name="Фантастика", slug="fantasy")

        self.assertEqual(category.name, "Фантастика")
        self.assertEqual(str(category), "Фантастика")

    def test_category_slug_must_be_unique(self):
        CategoryFactory(slug="fantasy")

        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                Category.objects.create(name="Інша", slug="fantasy")


class BookModelTests(TestCase):
    def setUp(self):
        self.category = CategoryFactory(name="Фантастика")

    def test_create_book(self):
        book = Book.objects.create(
            title="Дюна", author="Френк Герберт", description="Тестовий опис",
            price=Decimal("300.00"), stock=5, category=self.category,
        )

        self.assertEqual(book.title, "Дюна")
        self.assertEqual(book.price, Decimal("300.00"))
        self.assertEqual(book.category, self.category)
        self.assertEqual(str(book), "Дюна")

    def test_absolute_url(self):
        book = BookFactory()
        self.assertEqual(book.get_absolute_url(), f"/uk/catalog/{book.pk}/")

    def test_zero_price_is_not_allowed(self):
        book = BookFactory.build(price=Decimal("0.00"), category=self.category)

        with self.assertRaises(ValidationError) as error:
            book.full_clean()
        self.assertIn("price", error.exception.message_dict)

    def test_negative_price_is_not_allowed(self):
        book = BookFactory.build(price=Decimal("-100.00"), category=self.category)

        with self.assertRaises(ValidationError):
            book.full_clean()

    def test_positive_price_is_valid(self):
        book = BookFactory.build(price=Decimal("10.50"), category=self.category)
        book.full_clean()

    def test_books_are_ordered_by_title(self):
        BookFactory(title="Віно")
        BookFactory(title="Абетка")

        self.assertEqual(list(Book.objects.values_list("title", flat=True)), ["Абетка", "Віно"])

    def test_verbose_name_is_translated(self):
        with translation.override("uk"):
            self.assertEqual(str(Book._meta.verbose_name), "книга")
        with translation.override("en"):
            self.assertEqual(str(Book._meta.verbose_name), "book")
