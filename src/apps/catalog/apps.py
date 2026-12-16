from django.apps import AppConfig


class CatalogConfig(AppConfig):
    """Configuration for organic products catalog and inventory."""

    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.catalog"
