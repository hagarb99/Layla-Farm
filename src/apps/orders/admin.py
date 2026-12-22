from django.contrib import admin

from .models import Order, OrderItem


class OrderItemInline(admin.TabularInline):
    model = OrderItem
    extra = 0
    readonly_fields = ("product_name_en", "unit_price", "quantity", "line_total")


@admin.register(Order)
class OrderAdmin(admin.ModelAdmin):
    list_display = ("order_number", "customer_name", "customer_phone", "total_amount", "status", "stock_deducted", "delivered_at", "created_at")
    list_filter = ("status", "payment_method", "stock_deducted")
    search_fields = ("order_number", "customer_name", "customer_phone")
    readonly_fields = ("order_number", "delivered_at", "created_at", "updated_at")
    inlines = [OrderItemInline]
