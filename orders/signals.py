import logging

from django.conf import settings
from django.core.mail import send_mail
from django.db import transaction
from django.db.models.signals import post_save
from django.dispatch import receiver

from .models import Order


logger = logging.getLogger(__name__)


@receiver(post_save, sender=Order)
def send_order_created_email(sender, instance, created, **kwargs):
    """Queue a confirmation after a newly created order commits."""
    if not created or not instance.customer_email:
        return

    transaction.on_commit(
        lambda: send_order_email(instance.pk),
        robust=True,
    )


def send_order_email(order_id):
    """Load the committed order and send its confirmation email."""
    try:
        order = Order.objects.prefetch_related("items__product").get(pk=order_id)
    except Order.DoesNotExist:
        return

    if not order.customer_email:
        return

    # Avoid attempting SMTP authentication until a valid credential is configured.
    if (
        settings.EMAIL_BACKEND == "django.core.mail.backends.smtp.EmailBackend"
        and not settings.EMAIL_HOST_PASSWORD
    ):
        logger.warning(
            "Order email not sent for %s: SMTP password is not configured",
            order.order_number,
        )
        return

    product_lines = [
        f"- {item.product.title}: {item.quantity} шт. × "
        f"{item.unit_price:.2f} грн"
        for item in order.items.all()
    ]
    products_text = "\n".join(product_lines) or "(товарів немає)"
    message = (
        f"Вітаємо, {order.customer_name}!\n\n"
        "Дякуємо за ваше замовлення.\n"
        f"Номер замовлення: {order.order_number}\n"
        f"Товари:\n{products_text}\n\n"
        f"Кількість товарів: {order.total_quantity}\n"
        f"Сума замовлення: {order.total_amount:.2f} грн\n\n"
        "Ми зв'яжемося з вами для підтвердження замовлення.\n\n"
        "Дякуємо за покупку!"
    )

    try:
        send_mail(
            subject=f"Ваше замовлення №{order.order_number}",
            message=message,
            from_email=settings.DEFAULT_FROM_EMAIL,
            recipient_list=[order.customer_email],
            fail_silently=False,
        )
    except Exception:
        logger.exception(
            "Не вдалося надіслати email для замовлення %s",
            order.order_number,
        )
