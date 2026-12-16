from django.contrib.auth import get_user_model
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction

from .models import MODULE_PERMISSION_FIELDS, AdminProfile


User = get_user_model()


def get_admin_profile(user):
    """
    Resolve an AdminProfile for an authenticated staff user.
    Superusers created via `createsuperuser` automatically receive a SUPER_ADMIN profile.
    """
    if not user or not user.is_authenticated or not user.is_staff:
        return None

    profile = AdminProfile.objects.select_related("user").filter(user=user).first()
    if profile:
        if user.is_superuser and profile.role != AdminProfile.Role.SUPER_ADMIN:
            profile.role = AdminProfile.Role.SUPER_ADMIN
            profile.save(update_fields=["role", "updated_at"])
        return profile

    role = AdminProfile.Role.SUPER_ADMIN if user.is_superuser else AdminProfile.Role.ASSISTANT
    return AdminProfile.objects.create(user=user, role=role)


def _validate_actor_role_and_permissions(actor_profile, target_role, requested_perms):
    """Enforce 3-tier creation/permission delegation rules on the server."""
    allowed_roles = actor_profile.manageable_roles()
    if target_role not in allowed_roles:
        raise PermissionDenied("You are not allowed to assign this role.")

    if actor_profile.is_super_admin:
        return

    # Admin can only grant permissions that they themselves hold
    actor_perms = actor_profile.granted_module_permissions()
    forbidden_perms = {
        field for field in MODULE_PERMISSION_FIELDS if requested_perms.get(field) and field not in actor_perms
    }
    if forbidden_perms:
        raise ValidationError(
            "Admins can only assign module permissions that they hold themselves."
        )


def _sync_user_flags(user, role, is_active):
    user.is_staff = True
    user.is_superuser = role == AdminProfile.Role.SUPER_ADMIN
    user.is_active = bool(is_active)


@transaction.atomic
def create_team_member(
    *,
    actor_profile,
    username,
    email,
    first_name,
    last_name,
    password,
    role,
    permissions,
    is_active=True,
):
    """Create a new Super Admin, Admin, or Assistant respecting 3-tier hierarchy."""
    if not actor_profile or not actor_profile.can_manage_team():
        raise PermissionDenied("Team management permission required.")

    _validate_actor_role_and_permissions(actor_profile, role, permissions)

    user = User(
        username=username.strip(),
        email=(email or "").strip(),
        first_name=(first_name or "").strip(),
        last_name=(last_name or "").strip(),
    )
    _sync_user_flags(user, role, is_active)
    user.set_password(password)
    user.save()

    profile_kwargs = {
        "user": user,
        "role": role,
        "created_by": actor_profile.user,
    }
    for field in MODULE_PERMISSION_FIELDS:
        profile_kwargs[field] = True if role == AdminProfile.Role.SUPER_ADMIN else bool(permissions.get(field, False))

    return AdminProfile.objects.create(**profile_kwargs)


@transaction.atomic
def update_team_member(
    *,
    actor_profile,
    target_profile,
    email,
    first_name,
    last_name,
    role,
    permissions,
    is_active,
    new_password="",
):
    """Update an existing team member's details, role, permissions, and active status."""
    if not actor_profile or not actor_profile.can_manage_target(target_profile):
        raise PermissionDenied("You are not allowed to manage this user.")

    _validate_actor_role_and_permissions(actor_profile, role, permissions)

    target_user = target_profile.user

    # Safety guards: cannot deactivate/demote self, nor remove/deactivate last active Super Admin
    if target_user.pk == actor_profile.user.pk:
        if not is_active:
            raise ValidationError("You cannot deactivate your own account.")
        if actor_profile.is_super_admin and role != AdminProfile.Role.SUPER_ADMIN:
            raise ValidationError("You cannot demote your own Super Admin account.")

    was_active_super = target_profile.is_super_admin and target_user.is_active
    will_be_active_super = (role == AdminProfile.Role.SUPER_ADMIN) and bool(is_active)
    if was_active_super and not will_be_active_super:
        other_active_supers = (
            AdminProfile.objects.filter(role=AdminProfile.Role.SUPER_ADMIN, user__is_active=True)
            .exclude(pk=target_profile.pk)
            .count()
        )
        if other_active_supers == 0:
            raise ValidationError("Cannot deactivate or demote the last active Super Admin.")

    target_user.email = (email or "").strip()
    target_user.first_name = (first_name or "").strip()
    target_user.last_name = (last_name or "").strip()
    _sync_user_flags(target_user, role, is_active)
    if new_password:
        target_user.set_password(new_password)
    target_user.save()

    target_profile.role = role
    for field in MODULE_PERMISSION_FIELDS:
        if role == AdminProfile.Role.SUPER_ADMIN:
            setattr(target_profile, field, True)
        elif actor_profile.is_super_admin or field in actor_profile.granted_module_permissions():
            setattr(target_profile, field, bool(permissions.get(field, False)))
    target_profile.save()
    return target_profile


@transaction.atomic
def toggle_team_member_active(*, actor_profile, target_profile):
    """Activate or deactivate a team member respecting hierarchy and self/last-super guards."""
    if not actor_profile or not actor_profile.can_manage_target(target_profile):
        raise PermissionDenied("You are not allowed to change this user's status.")

    target_user = target_profile.user
    new_active = not target_user.is_active

    if target_user.pk == actor_profile.user.pk and not new_active:
        raise ValidationError("You cannot deactivate your own account.")

    if target_profile.is_super_admin and not new_active:
        other_active_supers = (
            AdminProfile.objects.filter(role=AdminProfile.Role.SUPER_ADMIN, user__is_active=True)
            .exclude(pk=target_profile.pk)
            .count()
        )
        if other_active_supers == 0:
            raise ValidationError("Cannot deactivate the last active Super Admin.")

    target_user.is_active = new_active
    target_user.save(update_fields=["is_active"])
    return target_profile
