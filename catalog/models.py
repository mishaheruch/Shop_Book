from xml.dom import ValidationErr

from django.db import models
from django.urls import reverse


class Book(models.Model):
    title = models.CharField(max_length=100)
    author = models.CharField(max_length=50, verbose_name="author")
    price = models.DecimalField(max_digits=10, decimal_places=2, verbose_name="price")
    description = models.TextField()
    stock = models.PositiveIntegerField()
    category = models.ForeignKey(
        "Category",
        on_delete=models.PROTECT,
        related_name="books",
        null=True,
        blank=True,
    )


    class Meta:
        verbose_name = "книга"
        verbose_name_plural = "книги"
        ordering = ["title"]

    def __str__(self):
        return self.title

    def get_absolute_url(self):
        return reverse("catalog:book_detail", kwargs={"pk": self.pk})

    def clean(self):
        if self.price <= 0:
            return ValidationErr('Ціна має бути більша за 0')


class Category(models.Model):
    name = models.CharField(max_length=50)
    slug = models.SlugField(max_length=50, unique=True)

    def __str__(self):
        return self.name
