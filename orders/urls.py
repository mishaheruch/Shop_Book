from django.urls import path

from . import views
from .views import (
    cart_detail, cart_add, cart_update, checkout, order_success, my_orders,
    payment_success, payment_cancelled,
)


app_name = "orders"

urlpatterns = [
    path("cart/", cart_detail, name="cart"),
    path("cart/add/<int:product_id>/", cart_add, name="cart_add"),
    path("cart/update/<int:product_id>/", cart_update, name="cart_update",),
    path("checkout/", checkout, name="checkout"),
    path("success/<int:order_id>/", order_success, name="order_success",),
    path("my-orders/", my_orders, name="my_orders"),
    path("payment/success/", payment_success, name="payment_success"),
    path("payment/cancelled/", payment_cancelled, name="payment_cancelled"),
    path("api/<int:order_id>/status/", views.order_status_api, name="api_order_status"),
]
