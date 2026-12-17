from django.apps import AppConfig


class CustomersConfig(AppConfig):
    """Configuration for customer profiles, storefront auth, and customer management."""

    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.customers"
    verbose_name = "Customers"
