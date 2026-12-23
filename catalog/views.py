from django.contrib import messages
from django.contrib.auth.mixins import LoginRequiredMixin, PermissionRequiredMixin
from django.contrib.messages.views import SuccessMessageMixin
from django.db.models import Avg, Q, Sum
from django.http import JsonResponse
from django.shortcuts import get_object_or_404
from django.urls import reverse_lazy
from django.utils.translation import gettext as _
from django.utils.translation import gettext_lazy
from django.views.generic import CreateView, DeleteView, DetailView, ListView, UpdateView

from catalog.forms import BookForm
from catalog.models import Book, Category

__all__ = (
    "BookCreateView", "BookDetailView", "BookDeleteView",
    "BookListView", "BookUpdateView", "CategoryBooksView", "CategoryListView",
    "book_list_api", "book_detail_api", "catalog_stats_api",
)


class BookListView(ListView):
    """
    Каталог книг із пошуком і пагінацією (по 5 на сторінку).

    GET-параметри: ``q`` — частина назви або імені автора, ``author`` — точне
    ім'я автора без урахування регістру. Фільтри можна поєднувати.
    """

    model = Book
    template_name = "catalog/book_list.html"
    context_object_name = "books"
    paginate_by = 5

    def get_queryset(self):
        """Повертає книги за фільтрами ``author`` і ``q``, відсортовані за назвою."""
        queryset = super().get_queryset()
        author = self.request.GET.get("author", "").strip()
        if author:
            queryset = queryset.filter(author__iexact=author)
        query = self.request.GET.get("q", "").strip()
        if query:
            queryset = queryset.filter(title__icontains=query) | queryset.filter(author__icontains=query)
        return queryset.order_by("title")

    def get_context_data(self, **kwargs):
        """Додає поточні фільтри, щоб показати їх у формі та посиланнях сторінок."""
        context = super().get_context_data(**kwargs)
        context["search_query"] = self.request.GET.get("q", "").strip()
        context["author_query"] = self.request.GET.get("author", "").strip()
        return context


class BookDetailView(DetailView): 
    """Сторінка однієї книги; 404, якщо книги не існує."""

    model = Book
    template_name = "catalog/book_detail.html"
    context_object_name = "book"


class BookCreateView(LoginRequiredMixin, PermissionRequiredMixin, SuccessMessageMixin, CreateView):
    """
    Додавання книги; потрібне право ``catalog.add_book``.

    Гостя перенаправляє на вхід, користувачу без права повертає 403.
    """

    model = Book
    form_class = BookForm
    template_name = "catalog/book_form.html"
    success_url = reverse_lazy("catalog:book_list")
    success_message = gettext_lazy("Книгу «%(title)s» додано до каталогу.")
    permission_required = "catalog.add_book"


class BookUpdateView(LoginRequiredMixin, PermissionRequiredMixin, SuccessMessageMixin, UpdateView):
    """Редагування книги; потрібне право ``catalog.change_book``."""

    model = Book
    form_class = BookForm
    template_name = "catalog/book_form.html"
    success_url = reverse_lazy("catalog:book_list")
    success_message = gettext_lazy("Дані книги «%(title)s» оновлено.")
    permission_required = "catalog.change_book"


class BookDeleteView(LoginRequiredMixin, PermissionRequiredMixin, DeleteView):
    """Видалення книги з підтвердженням; потрібне право ``catalog.delete_book``."""

    model = Book
    template_name = "catalog/book_confirm_delete.html"
    success_url = reverse_lazy("catalog:book_list")
    permission_required = "catalog.delete_book"

    def form_valid(self, form):
        """Видаляє книгу та показує повідомлення з її назвою."""
        title = self.object.title
        response = super().form_valid(form)
        messages.success(
            self.request,
            _("Книгу «%(title)s» видалено.") % {"title": title},
            extra_tags="delete",
        )
        return response


class CategoryListView(ListView):
    """Головна сторінка: категорії, у яких є хоча б одна книга."""

    model = Category
    template_name = "catalog/category_list.html"
    context_object_name = "categories"

    def get_queryset(self):
        """Повертає непорожні категорії без повторів, за алфавітом."""
        return Category.objects.filter(
            books__isnull=False
        ).distinct().order_by("name")


class CategoryBooksView(ListView):
    """Книги однієї категорії, яку вибрано за ``slug`` з адреси."""

    model = Book
    template_name = "catalog/category_books.html"
    context_object_name = "books"

    def get_queryset(self):
        """Знаходить категорію (або 404) і повертає її книги за алфавітом."""
        self.category = get_object_or_404(
            Category,
            slug=self.kwargs["slug"],
        )
        return Book.objects.filter(
            category=self.category
        ).order_by("title")

    def get_context_data(self, **kwargs):
        """Додає вибрану категорію до контексту шаблону."""
        context = super().get_context_data(**kwargs)
        context["category"] = self.category
        return context


def _book_to_dict(book):
    """Перетворює книгу на словник для JSON; ціна — рядок, щоб не втратити точність."""
    return {
        "id": book.pk,
        "title": book.title,
        "author": book.author,
        "price": str(book.price),
        "stock": book.stock,
        "category": book.category.name if book.category else None,
        "url": book.get_absolute_url(),
    }


async def book_list_api(request):
    """
    JSON API: список книг за алфавітом, не більше 50.

    Необов'язковий GET-параметр ``q`` шукає за назвою та автором.
    """
    queryset = Book.objects.select_related("category").order_by("title")
    query = request.GET.get("q", "").strip()
    if query:
        queryset = queryset.filter(Q(title__icontains=query) | Q(author__icontains=query))

    books = [_book_to_dict(book) async for book in queryset[:50]]
    return JsonResponse({"count": len(books), "results": books})


async def book_detail_api(request, pk):
    """JSON API: дані однієї книги або 404 з полем ``error``."""
    try:
        book = await Book.objects.select_related("category").aget(pk=pk)
    except Book.DoesNotExist:
        return JsonResponse({"error": _("Книгу не знайдено.")}, status=404)
    return JsonResponse(_book_to_dict(book))


async def catalog_stats_api(request):
    """
    JSON API: статистика каталогу.

    Повертає кількість книг, книг у наявності та категорій, загальний залишок
    і середню ціну (``null``, якщо книг немає).
    """
    books_count = await Book.objects.acount()
    in_stock_count = await Book.objects.filter(stock__gt=0).acount()
    categories_count = await Category.objects.acount()
    totals = await Book.objects.aaggregate(avg_price=Avg("price"), total_stock=Sum("stock"))

    avg_price = totals["avg_price"]
    return JsonResponse({
        "books": books_count,
        "in_stock": in_stock_count,
        "categories": categories_count,
        "total_stock": totals["total_stock"] or 0,
        "avg_price": f"{avg_price:.2f}" if avg_price is not None else None,
    })
