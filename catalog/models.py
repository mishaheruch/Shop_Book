from django.core.exceptions import ValidationError
from django.db import models
from django.urls import reverse
from django.utils.translation import gettext_lazy as _


class Book(models.Model):
    title = models.CharField(_("назва"), max_length=100)
    author = models.CharField(_("автор"), max_length=50)
    price = models.DecimalField(_("ціна"), max_digits=10, decimal_places=2)
    description = models.TextField(_("опис"))
    stock = models.PositiveIntegerField(_("залишок"))
    category = models.ForeignKey(
        "Category",
        on_delete=models.PROTECT,
        related_name="books",
        null=True,
        blank=True,
        verbose_name=_("категорія"),
    )

    class Meta:
        verbose_name = _("книга")
        verbose_name_plural = _("книги")
        ordering = ["title"]

    def __str__(self):
        return self.title

    def get_absolute_url(self):
        return reverse("catalog:book_detail", kwargs={"pk": self.pk})

    def clean(self):
        if self.price is not None and self.price <= 0:
            raise ValidationError({"price": _("Ціна має бути більша за 0.")})


class Category(models.Model):
    name = models.CharField(_("назва категорії"), max_length=50)
    slug = models.SlugField(_("slug"), max_length=50, unique=True)

    class Meta:
        verbose_name = _("категорія")
        verbose_name_plural = _("категорії")

    def __str__(self):
        return self.name
