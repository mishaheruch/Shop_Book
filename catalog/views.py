from django.contrib import messages
from django.contrib.auth.mixins import LoginRequiredMixin, PermissionRequiredMixin
from django.contrib.messages.views import SuccessMessageMixin
from django.urls import reverse_lazy
from django.views.generic import CreateView, DeleteView, DetailView, ListView, UpdateView
from catalog.forms import BookForm
from catalog.models import Book
from django.shortcuts import get_object_or_404
from catalog.models import Book, Category

__all__ = (
    "BookCreateView","BookDetailView","BookDeleteView",
    "BookListView","BookUpdateView","CategoryBooksView","CategoryListView"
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
    success_message = "Книгу «%(title)s» додано до каталогу."
    permission_required = "catalog.add_book"


class BookUpdateView(LoginRequiredMixin, PermissionRequiredMixin, SuccessMessageMixin, UpdateView):
    model = Book
    form_class = BookForm
    template_name = "catalog/book_form.html"
    success_url = reverse_lazy("catalog:book_list")
    success_message = "Дані книги «%(title)s» оновлено."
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
            f"Книгу «{title}» видалено.",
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
