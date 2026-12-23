from decimal import Decimal

import factory

from accounts.factories import UserFactory
from catalog.factories import BookFactory

from .models import DeliveryMethod, Order, OrderItem, PaymentMethod, Status


class OrderFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = Order

    user = factory.SubFactory(UserFactory)
    customer_name = "Тестовий покупець"
    customer_phone = "+380501234567"
    customer_email = ""
    status = Status.NEW
    delivery_method = DeliveryMethod.NOVA_POSHTA
    payment_method = PaymentMethod.CASH


class OrderItemFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = OrderItem

    order = factory.SubFactory(OrderFactory)
    product = factory.SubFactory(BookFactory)
    quantity = 2
    unit_price = Decimal("250.00")
