import uuid
from decimal import Decimal
from django.conf import settings
from django.contrib.auth import get_user_model
from django.db import models
from django.db.models import Sum, F, DecimalField, ExpressionWrapper
from django.utils.translation import gettext_lazy as _


class Status(models.TextChoices):
    NEW = "new", _("Нове")
    PROCESSING = "processing", _("В обробці")
    COMPLETED = "completed", _("Завершене")
    CANCELLED = "cancelled", _("Скасоване")


class DeliveryMethod(models.TextChoices):
    NOVA_POSHTA = "nova_poshta", _("Нова пошта")
    UKRPOSHTA = "ukrposhta", _("Укрпошта")
    PICKUP = "pickup", _("Самовивіз")


class PaymentMethod(models.TextChoices):
    CASH = "cash", _("Готівкою при отриманні")
    CARD = "card", _("Карткою")


class PaymentStatus(models.TextChoices):
    PENDING = "pending", _("Очікує оплати")
    PAID = "paid", _("Оплачено")
    FAILED = "failed", _("Помилка оплати")
    REFUNDED = "refunded", _("Повернено")


class Order(models.Model):
    order_number = models.UUIDField(
        verbose_name=_("номер замовлення"), default=uuid.uuid4,
        unique=True, editable=False,
    )
    user = models.ForeignKey(
        get_user_model(), on_delete=models.SET_NULL,
        null=True, blank=True, related_name="orders",
        verbose_name=_("користувач"),
    )
    customer_name = models.CharField(
        verbose_name=_("ім'я покупця"), max_length=150, blank=True,
    )
    customer_phone = models.CharField(
        verbose_name=_("номер телефону"), max_length=30, blank=True,
    )
    customer_email = models.EmailField(
        verbose_name=_("email покупця"), blank=True,
    )
    status = models.CharField(
        verbose_name=_("статус замовлення"), max_length=20,
        choices=Status.choices, default=Status.NEW,
    )
    total_quantity = models.PositiveIntegerField(
        verbose_name=_("загальна кількість товарів"), default=0,
    )
    total_amount = models.DecimalField(
        verbose_name=_("загальна сума"), max_digits=12,
        decimal_places=2, default=0,
    )
    comment = models.TextField(
        verbose_name=_("коментар до замовлення"), blank=True,
    )
    delivery_address = models.CharField(
        verbose_name=_("адреса доставки"), max_length=500, blank=True,
    )
    created_at = models.DateTimeField(
        verbose_name=_("дата створення"), auto_now_add=True,
    )
    updated_at = models.DateTimeField(
        verbose_name=_("дата редагування"), auto_now=True,
    )
    payment_status = models.CharField(
        verbose_name=_("статус оплати"), max_length=20,
        choices=PaymentStatus.choices, default=PaymentStatus.PENDING,
    )
    payment_method = models.CharField(
        verbose_name=_("спосіб оплати"), max_length=20,
        choices=PaymentMethod.choices, blank=True,
    )
    delivery_method = models.CharField(
        verbose_name=_("спосіб доставки"), max_length=20,
        choices=DeliveryMethod.choices, blank=True,
    )
    tracking_number = models.CharField(
        verbose_name=_("номер відстеження"), max_length=100, blank=True,
    )
    stripe_checkout_session_id = models.CharField(
        max_length=255, blank=True, null=True, unique=True,
        verbose_name="Stripe Checkout Session ID",
    )
    stripe_payment_intent_id = models.CharField(
        max_length=255, blank=True, null=True,
        verbose_name="Stripe Payment Intent ID",
    )

    class Meta:
        verbose_name = _("замовлення")
        verbose_name_plural = _("Замовлення")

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
    order = models.ForeignKey(
        Order, on_delete=models.CASCADE, related_name="items",
        verbose_name=_("замовлення"),
    )
    product = models.ForeignKey(
        "catalog.Book", on_delete=models.PROTECT, verbose_name=_("товар"),
    )
    quantity = models.PositiveIntegerField(_("кількість"))
    unit_price = models.DecimalField(_("ціна за одиницю"), max_digits=10, decimal_places=2)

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
        verbose_name=_("тип події"),
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "Stripe Webhook Event"
        verbose_name_plural = "Stripe Webhook Events"

    def __str__(self):
        return f"{self.event_type}: {self.event_id}"