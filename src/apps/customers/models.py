from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models

from .services import normalize_egyptian_phone


class CustomerProfile(models.Model):
    """Customer storefront profile keeping strict separation from staff/admin accounts."""

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="customer_profile",
    )
    phone = models.CharField(max_length=20, db_index=True)
    default_address = models.TextField(blank=True)
    city_area = models.CharField(max_length=120, blank=True)
    marketing_opt_in = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]

    def clean(self):
        super().clean()
        self.phone = normalize_egyptian_phone(self.phone)
        if self.user_id:
            if self.user.is_staff or self.user.is_superuser:
                raise ValidationError("Staff accounts cannot have a customer profile.")
            if hasattr(self.user, "admin_profile"):
                raise ValidationError("Admin accounts cannot have a customer profile.")

    @property
    def display_name(self):
        full_name = self.user.get_full_name().strip()
        return full_name or self.user.email or self.user.username

    def __str__(self):
        return f"{self.display_name} ({self.phone})"
