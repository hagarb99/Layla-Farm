from django.apps import AppConfig


class DashboardConfig(AppConfig):
    """Configuration for Layla Farm custom Admin Dashboard."""

    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.dashboard"
