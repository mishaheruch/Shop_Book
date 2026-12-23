from django.test import TestCase

from catalog.factories import CategoryFactory
from catalog.forms import BookForm


class BookFormTests(TestCase):
    def setUp(self):
        self.category = CategoryFactory()

    def book_data(self, **overrides):
        data = {
            "title": "Тіні забутих предків", "author": "Михайло Коцюбинський",
            "category": self.category.pk, "price": "199.99",
            "description": "Повість", "stock": 3,
        }
        data.update(overrides)
        return data

    def test_valid_form_saves_book(self):
        form = BookForm(data=self.book_data())

        self.assertTrue(form.is_valid(), form.errors)
        book = form.save()
        self.assertEqual(book.title, "Тіні забутих предків")

    def test_zero_price_is_invalid(self):
        form = BookForm(data=self.book_data(price="0"))

        self.assertFalse(form.is_valid())
        self.assertIn("price", form.errors)

    def test_title_is_required(self):
        form = BookForm(data=self.book_data(title=""))

        self.assertFalse(form.is_valid())
        self.assertIn("title", form.errors)

    def test_negative_stock_is_invalid(self):
        form = BookForm(data=self.book_data(stock=-1))

        self.assertFalse(form.is_valid())
        self.assertIn("stock", form.errors)
