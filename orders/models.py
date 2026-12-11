import uuid
from decimal import Decimal
from django.conf import settings
from django.contrib.auth import get_user_model
from django.db import models
from django.db.models import Sum, F, DecimalField, ExpressionWrapper


class Status(models.TextChoices):
    NEW = "new", "Нове"
    PROCESSING = "processing", "В обробці"
    COMPLETED = "completed", "Завершене"
    CANCELLED = "cancelled", "Скасоване"


class DeliveryMethod(models.TextChoices):
    NOVA_POSHTA = "nova_poshta", "Нова пошта"
    UKRPOSHTA = "ukrposhta", "Укрпошта"
    PICKUP = "pickup", "Самовивіз"


class PaymentMethod(models.TextChoices):
    CASH = "cash", "Готівкою при отриманні"
    CARD = "card", "Карткою"


class PaymentStatus(models.TextChoices):
    PENDING = "pending", "Очікує оплати"
    PAID = "paid", "Оплачено"
    FAILED = "failed", "Помилка оплати"
    REFUNDED = "refunded", "Повернено"


class Order(models.Model):
    order_number = models.UUIDField(
        verbose_name="Номер замовлення", default=uuid.uuid4,
        unique=True, editable=False,
    )
    user = models.ForeignKey(
        get_user_model(), on_delete=models.SET_NULL,
        null=True, blank=True, related_name="orders",
        verbose_name="Користувач",
    )
    customer_name = models.CharField(
        verbose_name="Ім'я покупця", max_length=150, blank=True,
    )
    customer_phone = models.CharField(
        verbose_name="Номер телефону", max_length=30, blank=True,
    )
    customer_email = models.EmailField(
        verbose_name="Email покупця", blank=True,
    )
    status = models.CharField(
        verbose_name="Статус замовлення", max_length=20,
        choices=Status.choices, default=Status.NEW,
    )
    total_quantity = models.PositiveIntegerField(
        verbose_name="Загальна кількість товарів", default=0,
    )
    total_amount = models.DecimalField(
        verbose_name="Загальна сума", max_digits=12,
        decimal_places=2, default=0,
    )
    comment = models.TextField(
        verbose_name="Коментар до замовлення", blank=True,
    )
    delivery_address = models.CharField(
        verbose_name="Адреса доставки", max_length=500, blank=True,
    )
    created_at = models.DateTimeField(
        verbose_name="Дата створення", auto_now_add=True,
    )
    updated_at = models.DateTimeField(
        verbose_name="Дата редагування", auto_now=True,
    )
    payment_status = models.CharField(
        verbose_name="Статус оплати", max_length=20,
        choices=PaymentStatus.choices, default=PaymentStatus.PENDING,
    )
    payment_method = models.CharField(
        verbose_name="Спосіб оплати", max_length=20,
        choices=PaymentMethod.choices, blank=True,
    )
    delivery_method = models.CharField(
        verbose_name="Спосіб доставки", max_length=20,
        choices=DeliveryMethod.choices, blank=True,
    )
    tracking_number = models.CharField(
        verbose_name="Номер відстеження", max_length=100, blank=True,
    )
    stripe_checkout_session_id = models.CharField(
        max_length=255, blank=True, null=True, unique=True,
        verbose_name="Stripe Checkout Session ID",
    )
    stripe_payment_intent_id = models.CharField(
        max_length=255, blank=True, null=True,
        verbose_name="Stripe Payment Intent ID",
    )

    def recalculate_totals(self):
        line_total = ExpressionWrapper(
            F("quantity") * F("unit_price"),
            output_field=DecimalField(max_digits=12, decimal_places=2),
        )
        totals = self.items.aggregate(
            amount=Sum(line_total), quantity=Sum("quantity"),
        )
        self.total_amount = totals["amount"] or 0
        self.total_quantity = totals["quantity"] or 0
        self.save(update_fields=["total_amount", "total_quantity"])

    def __str__(self):
        return str(self.order_number)


class OrderItem(models.Model):
    order = models.ForeignKey(Order, on_delete=models.CASCADE, related_name="items")
    product = models.ForeignKey("catalog.Book", on_delete=models.PROTECT)
    quantity = models.PositiveIntegerField()
    unit_price = models.DecimalField(max_digits=10, decimal_places=2)

    @property
    def line_total(self):
        # У адмінці рядок порожньої форми інлайна ще без ціни/кількості.
        if self.unit_price is None or self.quantity is None:
            return Decimal("0.00")
        return self.unit_price * self.quantity

    def __str__(self):
        return f"{self.product} × {self.quantity}"

class StripeWebhookEvent(models.Model):
    event_id = models.CharField(
        max_length=255,
        unique=True,
        verbose_name="Stripe Event ID",
    )
    event_type = models.CharField(
        max_length=100,
        verbose_name="Тип події",
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "Stripe Webhook Event"
        verbose_name_plural = "Stripe Webhook Events"

    def __str__(self):
        return f"{self.event_type}: {self.event_id}"