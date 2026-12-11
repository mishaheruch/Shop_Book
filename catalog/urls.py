from django.urls import path

from catalog.views import *

app_name = "catalog"

urlpatterns = [
    path("catalog/", BookListView.as_view(), name="book_list"),
    path("catalog/add/", BookCreateView.as_view(), name="book_create"),
    path("catalog/<int:pk>/", BookDetailView.as_view(), name="book_detail"),
    path("catalog/<int:pk>/edit/", BookUpdateView.as_view(), name="book_update"),
    path("catalog/<int:pk>/delete/", BookDeleteView.as_view(), name="book_delete"),
    path("", CategoryListView.as_view(), name="home"),
    path("categories/<slug:slug>/",CategoryBooksView.as_view(),name="category_books",),
]