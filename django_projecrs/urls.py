from django.contrib import admin
from django.conf import settings
from django.urls import path, include

app_name = "catalog"

urlpatterns = [
    path("admin/", admin.site.urls),
    path("accounts/", include(("accounts.urls", "accounts"), namespace="accounts")),
    path("", include(("catalog.urls", "catalog"), namespace = "catalog")),
    path("orders/", include(("orders.urls", "orders"), namespace="orders")),
]

if settings.DEBUG:
    urlpatterns.append(path('silk/', include('silk.urls', namespace='silk')))

handler404 = "catalog.handlers.handler404"
handler500 = "catalog.handlers.handler500"
