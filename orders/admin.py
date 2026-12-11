from django.contrib import admin

from .models import Order, OrderItem


class OrderItemInline(admin.TabularInline):
    model = OrderItem
    fields = ("product", "quantity", "unit_price", "line_total")
    readonly_fields = ("line_total",)
    extra = 0
    show_change_link = True
    autocomplete_fields = ("product",)


@admin.register(Order)
class OrderAdmin(admin.ModelAdmin):
    list_display = ("order_number", "customer_name", "status", "total_amount", "created_at")
    list_filter = ("status", "delivery_method", "payment_method", "created_at")
    search_fields = ("order_number", "customer_name", "customer_phone", "customer_email")
    inlines = (OrderItemInline,)

    def save_related(self, request, form, formsets, change):
        super().save_related(request, form, formsets, change)
        form.instance.recalculate_totals()
