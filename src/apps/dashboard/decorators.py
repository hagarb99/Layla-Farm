from functools import wraps

from django.conf import settings
from django.core.exceptions import PermissionDenied
from django.shortcuts import redirect

from apps.accounts.services import get_admin_profile


def staff_required(view_func):
    """Allow access only to active authenticated dashboard users (Super Admin, Admin, Assistant)."""

    @wraps(view_func)
    def _wrapped(request, *args, **kwargs):
        if not request.user.is_authenticated:
            return redirect(
                f"{settings.LOGIN_URL}?next={request.get_full_path()}"
                if settings.LOGIN_URL.startswith("/")
                else "dashboard:login"
            )
        if not request.user.is_staff or not request.user.is_active:
            raise PermissionDenied("Administrator access required.")
        request.admin_profile = get_admin_profile(request.user)
        return view_func(request, *args, **kwargs)

    return _wrapped


def module_permission_required(perm_field):
    """Enforce module-level RBAC permission on a dashboard view."""

    def decorator(view_func):
        @staff_required
        @wraps(view_func)
        def _wrapped(request, *args, **kwargs):
            profile = getattr(request, "admin_profile", None) or get_admin_profile(request.user)
            if not profile or not profile.has_module_permission(perm_field):
                raise PermissionDenied("You do not have permission to access this module.")
            return view_func(request, *args, **kwargs)

        return _wrapped

    return decorator


def team_manager_required(view_func):
    """Allow access to Team Management only for Super Admins and Admins (never Assistants)."""

    @staff_required
    @wraps(view_func)
    def _wrapped(request, *args, **kwargs):
        profile = getattr(request, "admin_profile", None) or get_admin_profile(request.user)
        if not profile or not profile.can_manage_team():
            raise PermissionDenied("Team management access is restricted to Super Admins and Admins.")
        return view_func(request, *args, **kwargs)

    return _wrapped
