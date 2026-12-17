from functools import wraps
from urllib.parse import quote

from django.conf import settings
from django.core.exceptions import PermissionDenied
from django.shortcuts import redirect
from django.urls import reverse

from .services import get_customer_profile


def customer_required(view_func):
    """
    Allow access only to active authenticated non-staff customers with a CustomerProfile.
    Redirects anonymous visitors explicitly to the customer login URL (keeping staff LOGIN_URL separate).
    """

    @wraps(view_func)
    def _wrapped(request, *args, **kwargs):
        if not request.user.is_authenticated:
            login_url = reverse(getattr(settings, "CUSTOMER_LOGIN_URL", "customers:login"))
            return redirect(f"{login_url}?next={quote(request.get_full_path(), safe='/:?=&')}")
        if request.user.is_staff or request.user.is_superuser or not request.user.is_active:
            raise PermissionDenied("Customer account access only.")
        profile = get_customer_profile(request.user)
        if not profile:
            raise PermissionDenied("Customer profile required.")
        request.customer_profile = profile
        return view_func(request, *args, **kwargs)

    return _wrapped
