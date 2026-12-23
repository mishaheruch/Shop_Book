from django.conf import settings
from django.conf.urls.i18n import i18n_patterns
from django.contrib import admin
from django.urls import path, include

from orders.views import stripe_webhook

from .views import set_language

urlpatterns = [
    path("admin/", admin.site.urls),
    path("i18n/setlang/", set_language, name="set_language"),
    path("orders/stripe/webhook/", stripe_webhook, name="stripe_webhook"),
]

urlpatterns += i18n_patterns(
    path("accounts/", include(("accounts.urls", "accounts"), namespace="accounts")),
    path("", include(("catalog.urls", "catalog"), namespace="catalog")),
    path("orders/", include(("orders.urls", "orders"), namespace="orders")),
)

if settings.DEBUG:
    urlpatterns.append(path("silk/", include("silk.urls", namespace="silk")))

handler404 = "catalog.handlers.handler404"
handler500 = "catalog.handlers.handler500"
