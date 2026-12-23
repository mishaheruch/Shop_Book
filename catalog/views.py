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
    model = Book
    template_name = "catalog/book_list.html"
    context_object_name = "books"
    paginate_by = 5

    def get_queryset(self):
        queryset = super().get_queryset()
        author = self.request.GET.get("author", "").strip()
        if author:
            queryset = queryset.filter(author__iexact=author)
        query = self.request.GET.get("q", "").strip()
        if query:
            queryset = queryset.filter(title__icontains=query) | queryset.filter(author__icontains=query)
        return queryset.order_by("title")

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["search_query"] = self.request.GET.get("q", "").strip()
        context["author_query"] = self.request.GET.get("author", "").strip()
        return context


class BookDetailView(DetailView): 
    model = Book
    template_name = "catalog/book_detail.html"
    context_object_name = "book"


class BookCreateView(LoginRequiredMixin, PermissionRequiredMixin, SuccessMessageMixin, CreateView):
    model = Book
    form_class = BookForm
    template_name = "catalog/book_form.html"
    success_url = reverse_lazy("catalog:book_list")
    success_message = gettext_lazy("Книгу «%(title)s» додано до каталогу.")
    permission_required = "catalog.add_book"


class BookUpdateView(LoginRequiredMixin, PermissionRequiredMixin, SuccessMessageMixin, UpdateView):
    model = Book
    form_class = BookForm
    template_name = "catalog/book_form.html"
    success_url = reverse_lazy("catalog:book_list")
    success_message = gettext_lazy("Дані книги «%(title)s» оновлено.")
    permission_required = "catalog.change_book"


class BookDeleteView(LoginRequiredMixin, PermissionRequiredMixin, DeleteView):
    model = Book
    template_name = "catalog/book_confirm_delete.html"
    success_url = reverse_lazy("catalog:book_list")
    permission_required = "catalog.delete_book"

    def form_valid(self, form):
        title = self.object.title
        response = super().form_valid(form)
        messages.success(
            self.request,
            _("Книгу «%(title)s» видалено.") % {"title": title},
            extra_tags="delete",
        )
        return response


class CategoryListView(ListView):
    model = Category
    template_name = "catalog/category_list.html"
    context_object_name = "categories"

    def get_queryset(self):
        return Category.objects.filter(
            books__isnull=False
        ).distinct().order_by("name")


class CategoryBooksView(ListView):
    model = Book
    template_name = "catalog/category_books.html"
    context_object_name = "books"

    def get_queryset(self):
        self.category = get_object_or_404(
            Category,
            slug=self.kwargs["slug"],
        )
        return Book.objects.filter(
            category=self.category
        ).order_by("title")

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["category"] = self.category
        return context


def _book_to_dict(book):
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
    queryset = Book.objects.select_related("category").order_by("title")
    query = request.GET.get("q", "").strip()
    if query:
        queryset = queryset.filter(Q(title__icontains=query) | Q(author__icontains=query))

    books = [_book_to_dict(book) async for book in queryset[:50]]
    return JsonResponse({"count": len(books), "results": books})


async def book_detail_api(request, pk):
    try:
        book = await Book.objects.select_related("category").aget(pk=pk)
    except Book.DoesNotExist:
        return JsonResponse({"error": _("Книгу не знайдено.")}, status=404)
    return JsonResponse(_book_to_dict(book))


async def catalog_stats_api(request):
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
