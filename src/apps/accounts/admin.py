from django.contrib import admin

from .models import AdminProfile


@admin.register(AdminProfile)
class AdminProfileAdmin(admin.ModelAdmin):
    list_display = (
        "user",
        "role",
        "can_manage_products",
        "can_manage_categories",
        "can_manage_units",
        "can_manage_orders",
        "can_view_customers",
    )
    list_filter = ("role",)
    search_fields = ("user__username", "user__email")
