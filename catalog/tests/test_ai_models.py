"""AI-тести моделей каталогу: обмеження полів і зв'язки, яких немає в test_models.py."""
from decimal import Decimal

from django.core.exceptions import ValidationError
from django.db.models import ProtectedError
from django.test import TestCase

from catalog.factories import BookFactory, CategoryFactory
from catalog.models import Book, Category


class BookModelAITests(TestCase):
    def assertInvalid(self, field, **values):
        book = BookFactory.build(category=None, **values)
        with self.assertRaises(ValidationError) as error:
            book.full_clean()
        self.assertEqual(list(error.exception.message_dict), [field])

    def test_title_and_author_length_limits(self):
        # Generated with AI, reviewed and modified
        BookFactory.build(category=None, title="а" * 100, author="б" * 50).full_clean()

        self.assertInvalid("title", title="а" * 101)
        self.assertInvalid("author", author="б" * 51)

    def test_required_text_fields_cannot_be_blank(self):
        # Generated with AI, reviewed and modified
        for field in ("title", "author", "description"):
            with self.subTest(field=field):
                self.assertInvalid(field, **{field: ""})

    def test_missing_price_is_reported_without_crash(self):
        # Generated with AI, reviewed and modified
        self.assertInvalid("price", price=None)

    def test_smallest_price_is_valid_but_third_decimal_is_not(self):
        # Generated with AI, reviewed and modified
        BookFactory.build(category=None, price=Decimal("0.01")).full_clean()

        self.assertInvalid("price", price=Decimal("10.555"))

    def test_stock_can_be_zero_but_not_negative(self):
        # Generated with AI, reviewed and modified
        BookFactory.build(category=None, stock=0).full_clean()

        self.assertInvalid("stock", stock=-1)

    def test_book_can_exist_without_category(self):
        # Generated with AI, reviewed and modified
        book = BookFactory(category=None)

        self.assertIsNone(Book.objects.get(pk=book.pk).category)


class CategoryModelAITests(TestCase):
    def test_books_are_available_through_related_name(self):
        # Generated with AI, reviewed and modified
        category = CategoryFactory()
        book = BookFactory(category=category)
        BookFactory()

        self.assertEqual(list(category.books.all()), [book])

    def test_category_with_books_cannot_be_deleted(self):
        # Generated with AI, reviewed and modified
        category = BookFactory().category

        with self.assertRaises(ProtectedError):
            category.delete()

        self.assertTrue(Category.objects.filter(pk=category.pk).exists())

    def test_empty_category_can_be_deleted(self):
        # Generated with AI, reviewed and modified
        category = CategoryFactory()

        category.delete()

        self.assertFalse(Category.objects.exists())

    def test_slug_accepts_only_url_safe_characters(self):
        # Generated with AI, reviewed and modified
        CategoryFactory.build(slug="sci-fi_2026").full_clean()

        for slug in ("з пробілом", "фантастика", "a/b"):
            with self.subTest(slug=slug), self.assertRaises(ValidationError) as error:
                CategoryFactory.build(slug=slug).full_clean()
            self.assertIn("slug", error.exception.message_dict)
