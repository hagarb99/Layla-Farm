from django.apps import AppConfig


class OrdersConfig(AppConfig):
    """Configuration for shopping cart, COD checkout, and order management."""

    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.orders"
