from django.apps import AppConfig


class AccountsConfig(AppConfig):
    """Configuration for 3-tier admin roles and module-level RBAC."""

    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.accounts"
