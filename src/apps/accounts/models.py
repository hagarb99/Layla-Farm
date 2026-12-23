from django.conf import settings
from django.db import models


MODULE_PERMISSION_FIELDS = (
    "can_manage_products",
    "can_manage_categories",
    "can_manage_units",
    "can_manage_orders",
    "can_view_customers",
    "can_view_reports",
    "can_manage_cms",
    "can_manage_activities",
    "can_manage_community",
    "can_manage_gallery_content",
)


class AdminProfile(models.Model):
    """Role and module-level permission profile for dashboard users."""

    class Role(models.TextChoices):
        SUPER_ADMIN = "super_admin", "Super Admin"
        ADMIN = "admin", "Admin"
        ASSISTANT = "assistant", "Assistant"

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="admin_profile",
    )
    role = models.CharField(
        max_length=20,
        choices=Role.choices,
        default=Role.ASSISTANT,
    )

    # Phase 1 active modules
    can_manage_products = models.BooleanField(default=False)
    can_manage_categories = models.BooleanField(default=False)
    can_manage_units = models.BooleanField(default=False)
    can_manage_orders = models.BooleanField(default=False)
    can_view_customers = models.BooleanField(default=False)
    can_view_reports = models.BooleanField(default=False)
    can_manage_cms = models.BooleanField(default=False)

    # Future-ready module toggles (Phases 3-4)
    can_manage_activities = models.BooleanField(default=False)
    can_manage_community = models.BooleanField(default=False)
    can_manage_gallery_content = models.BooleanField(default=False)

    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="created_admin_profiles",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["role", "user__username"]

    @property
    def is_super_admin(self):
        return self.role == self.Role.SUPER_ADMIN or self.user.is_superuser

    @property
    def is_admin(self):
        return self.role == self.Role.ADMIN and not self.user.is_superuser

    @property
    def is_assistant(self):
        return self.role == self.Role.ASSISTANT and not self.user.is_superuser

    def has_module_permission(self, perm_field):
        """Return True if user is active staff and has access to `perm_field`."""
        if not self.user.is_active or not self.user.is_staff:
            return False
        if self.is_super_admin:
            return True
        if perm_field not in MODULE_PERMISSION_FIELDS:
            return False
        return bool(getattr(self, perm_field, False))

    def granted_module_permissions(self):
        """Return set of module permission field names granted to this user."""
        if self.is_super_admin:
            return set(MODULE_PERMISSION_FIELDS)
        return {field for field in MODULE_PERMISSION_FIELDS if getattr(self, field, False)}

    def can_manage_team(self):
        """Super Admins and Admins can access Team Management (Assistants cannot)."""
        return self.user.is_active and self.user.is_staff and (self.is_super_admin or self.is_admin)

    def manageable_roles(self):
        """Return list of role keys this actor is permitted to create/manage."""
        if self.is_super_admin:
            return [self.Role.SUPER_ADMIN, self.Role.ADMIN, self.Role.ASSISTANT]
        if self.is_admin:
            return [self.Role.ASSISTANT]
        return []

    def can_manage_target(self, target_profile):
        """Return True if actor can edit, assign permissions, or toggle activation of target."""
        if self.is_super_admin:
            return True
        if self.is_admin:
            return target_profile.is_assistant
        return False

    def __str__(self):
        return f"{self.user.username} ({self.get_role_display()})"
