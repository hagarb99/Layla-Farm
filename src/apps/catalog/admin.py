from django.contrib import admin

from .models import Category, MeasurementUnit, Product


@admin.register(Category)
class CategoryAdmin(admin.ModelAdmin):
    list_display = ("name_en", "name_ar", "display_order", "is_active")
    list_filter = ("is_active",)
    search_fields = ("name_en", "name_ar")


@admin.register(MeasurementUnit)
class MeasurementUnitAdmin(admin.ModelAdmin):
    list_display = ("name_en", "symbol_en", "name_ar", "symbol_ar", "is_active")
    list_filter = ("is_active",)


@admin.register(Product)
class ProductAdmin(admin.ModelAdmin):
    list_display = ("name_en", "category", "price", "unit", "stock_quantity", "is_active", "is_coming_soon")
    list_filter = ("category", "is_active", "is_coming_soon")
    search_fields = ("name_en", "name_ar", "sku")
