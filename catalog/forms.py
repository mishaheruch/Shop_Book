from django import forms
from django.utils.translation import gettext_lazy as _

from catalog.models import Book


class BookForm(forms.ModelForm):
    class Meta:
        model = Book
        fields = ("title", "author", "category", "price", "description", "stock")
        labels = {
            "title": _("Назва книги"),
            "author": _("Автор"),
            "category": _("Категорія"),
            "price": _("Ціна"),
            "description": _("Опис"),
            "stock": _("Кількість на складі"),
        }
        widgets = {
            "title": forms.TextInput(attrs={"class": "form-control"}),
            "author": forms.TextInput(attrs={"class": "form-control"}),
            "category": forms.Select(attrs={"class": "form-select"}),
            "price": forms.NumberInput(attrs={"class": "form-control", "step": "0.01"}),
            "description": forms.Textarea(attrs={"class": "form-control", "rows": 4}),
            "stock": forms.NumberInput(attrs={"class": "form-control", "min": 0}),
        }
