from django.contrib import admin

from .models import CustomerProfile


@admin.register(CustomerProfile)
class CustomerProfileAdmin(admin.ModelAdmin):
    list_display = ("user", "phone", "city_area", "marketing_opt_in", "created_at")
    list_filter = ("marketing_opt_in", "user__is_active")
    search_fields = ("user__email", "user__first_name", "user__last_name", "phone")
