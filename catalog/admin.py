from django.contrib import admin
from .models import Book, Category
from .models import Book


@admin.register(Book)
class BookAdmin(admin.ModelAdmin): #регестрація в адмінці моделів і фільтр, пошук
    search_fields = ('title', 'author')
    list_filter = ('stock', 'author')


@admin.register(Category)
class CategoryAdmin(admin.ModelAdmin):
    list_display = ("name", "slug")
    search_fields = ("name", "slug")