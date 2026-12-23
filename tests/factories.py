from decimal import Decimal

import factory
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Permission

from catalog.models import Book, Category
from orders.models import DeliveryMethod, Order, OrderItem, PaymentMethod

DEFAULT_PASSWORD = "TestPass!12345"


class UserFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = get_user_model()
        django_get_or_create = ("username",)

    username = factory.Sequence(lambda n: f"user{n}")
    email = factory.LazyAttribute(lambda u: f"{u.username}@example.com")
    first_name = factory.Faker("first_name")
    last_name = factory.Faker("last_name")
    phone = "+380501234567"
    password = factory.django.Password(DEFAULT_PASSWORD)


class ContentManagerFactory(UserFactory):
    class Meta:
        skip_postgeneration_save = True

    username = factory.Sequence(lambda n: f"manager{n}")

    @factory.post_generation
    def book_permissions(self, create, extracted, **kwargs):
        if not create:
            return
        codenames = extracted or ("add_book", "change_book", "delete_book")
        self.user_permissions.add(
            *Permission.objects.filter(content_type__app_label="catalog", codename__in=codenames)
        )


class CategoryFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = Category

    name = factory.Sequence(lambda n: f"Category {n}")
    slug = factory.Sequence(lambda n: f"category-{n}")


class BookFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = Book

    title = factory.Sequence(lambda n: f"Book {n:03d}")
    author = factory.Faker("name")
    price = Decimal("250.00")
    description = factory.Faker("sentence")
    stock = 10
    category = factory.SubFactory(CategoryFactory)


class OrderFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = Order

    user = factory.SubFactory(UserFactory)
    customer_name = factory.Faker("name")
    customer_phone = "+380501234567"
    customer_email = ""
    delivery_method = DeliveryMethod.NOVA_POSHTA
    payment_method = PaymentMethod.CASH


class OrderItemFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = OrderItem

    order = factory.SubFactory(OrderFactory)
    product = factory.SubFactory(BookFactory)
    quantity = 1
    unit_price = factory.LazyAttribute(lambda item: item.product.price)
