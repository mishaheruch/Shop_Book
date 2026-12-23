import logging

from django.conf import settings
from django.core.mail import send_mail
from django.db import transaction
from django.db.models.signals import post_save
from django.dispatch import receiver
from django.utils.translation import gettext as _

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
        _("- %(title)s: %(quantity)s шт. × %(price).2f грн") % {
            "title": item.product.title,
            "quantity": item.quantity,
            "price": item.unit_price,
        }
        for item in order.items.all()
    ]
    products_text = "\n".join(product_lines) or _("(товарів немає)")
    message = _(
        "Вітаємо, %(name)s!\n\n"
        "Дякуємо за ваше замовлення.\n"
        "Номер замовлення: %(number)s\n"
        "Товари:\n%(items)s\n\n"
        "Кількість товарів: %(quantity)s\n"
        "Сума замовлення: %(amount).2f грн\n\n"
        "Ми зв'яжемося з вами для підтвердження замовлення.\n\n"
        "Дякуємо за покупку!"
    ) % {
        "name": order.customer_name,
        "number": order.order_number,
        "items": products_text,
        "quantity": order.total_quantity,
        "amount": order.total_amount,
    }

    try:
        send_mail(
            subject=_("Ваше замовлення №%(number)s") % {"number": order.order_number},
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
