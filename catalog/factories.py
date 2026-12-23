from decimal import Decimal

import factory

from .models import Book, Category


class CategoryFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = Category

    name = factory.Sequence(lambda n: f"Категорія {n}")
    slug = factory.Sequence(lambda n: f"category-{n}")


class BookFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = Book

    title = factory.Sequence(lambda n: f"Книга {n:03d}")
    author = factory.Sequence(lambda n: f"Автор {n}")
    description = "Тестовий опис книги"
    price = Decimal("250.00")
    stock = 10
    category = factory.SubFactory(CategoryFactory)
