from django import forms

from catalog.models import Book


class BookForm(forms.ModelForm):
    class Meta:
        model = Book
        fields = ("title", "author", "category", "price", "description", "stock")
        labels = {
            "title": "Назва книги",
            "author": "Автор",
            "category": "Категорія",
            "price": "Ціна",
            "description": "Опис",
            "stock": "Кількість на складі",
        }
        widgets = {
            "title": forms.TextInput(attrs={"class": "form-control"}),
            "author": forms.TextInput(attrs={"class": "form-control"}),
            "category": forms.Select(attrs={"class": "form-select"}),
            "price": forms.NumberInput(attrs={"class": "form-control", "step": "0.01"}),
            "description": forms.Textarea(attrs={"class": "form-control", "rows": 4}),
            "stock": forms.NumberInput(attrs={"class": "form-control", "min": 0}),
        }
