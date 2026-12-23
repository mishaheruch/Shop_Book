from decimal import Decimal

import pytest
from django.core.exceptions import ValidationError
from django.db import IntegrityError
from django.utils import translation

from catalog.models import Book, Category
from orders.models import OrderItem, PaymentStatus, Status, StripeWebhookEvent
from tests.factories import (
    BookFactory,
    CategoryFactory,
    OrderFactory,
    OrderItemFactory,
    UserFactory,
)

pytestmark = pytest.mark.django_db


def test_book_str_returns_title():
    assert str(BookFactory(title="Кобзар")) == "Кобзар"


def test_book_absolute_url_points_to_detail_page():
    book = BookFactory()
    assert book.get_absolute_url() == f"/uk/catalog/{book.pk}/"


def test_book_clean_rejects_non_positive_price():
    book = BookFactory.build(price=Decimal("0"))
    with pytest.raises(ValidationError) as exc:
        book.clean()
    assert "price" in exc.value.message_dict


def test_book_clean_accepts_positive_price():
    BookFactory.build(price=Decimal("10.50")).clean()


def test_books_are_ordered_by_title():
    BookFactory(title="Віно")
    BookFactory(title="Абетка")
    assert list(Book.objects.values_list("title", flat=True)) == ["Абетка", "Віно"]


def test_category_str_returns_name():
    assert str(CategoryFactory(name="Поезія")) == "Поезія"


def test_category_slug_must_be_unique():
    CategoryFactory(slug="poetry")
    with pytest.raises(IntegrityError):
        Category.objects.create(name="Інша", slug="poetry")


def test_order_defaults():
    order = OrderFactory()
    assert order.status == Status.NEW
    assert order.payment_status == PaymentStatus.PENDING
    assert order.order_number is not None
    assert str(order) == str(order.order_number)


def test_order_recalculate_totals():
    order = OrderFactory()
    OrderItemFactory(order=order, quantity=2, unit_price=Decimal("100.00"))
    OrderItemFactory(order=order, quantity=1, unit_price=Decimal("55.50"))

    order.recalculate_totals()
    order.refresh_from_db()

    assert order.total_amount == Decimal("255.50")
    assert order.total_quantity == 3


def test_order_recalculate_totals_without_items_is_zero():
    order = OrderFactory()
    order.recalculate_totals()
    assert order.total_amount == 0
    assert order.total_quantity == 0


def test_order_item_line_total():
    item = OrderItemFactory(quantity=3, unit_price=Decimal("20.00"))
    assert item.line_total == Decimal("60.00")


def test_order_item_line_total_is_zero_when_empty():
    assert OrderItem().line_total == Decimal("0.00")


def test_order_item_str():
    item = OrderItemFactory(product=BookFactory(title="Дюна"), quantity=2)
    assert str(item) == "Дюна × 2"


def test_custom_user_str_returns_username():
    assert str(UserFactory(username="reader")) == "reader"


def test_stripe_webhook_event_str():
    event = StripeWebhookEvent.objects.create(event_id="evt_1", event_type="checkout.session.completed")
    assert str(event) == "checkout.session.completed: evt_1"


@pytest.mark.parametrize(
    ("language", "expected"),
    [("uk", "книга"), ("en", "book")],
)
def test_model_verbose_name_is_translated(language, expected):
    with translation.override(language):
        assert str(Book._meta.verbose_name) == expected


@pytest.mark.parametrize(
    ("language", "expected"),
    [("uk", "Оплачено"), ("en", "Paid")],
)
def test_choices_labels_are_translated(language, expected):
    order = OrderFactory(payment_status=PaymentStatus.PAID)
    with translation.override(language):
        assert str(order.get_payment_status_display()) == expected
