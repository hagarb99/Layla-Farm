from django import template
from django.utils.translation import get_language

from apps.core.labels import (
    get_order_status_icon,
    get_order_status_label,
    get_payment_method_label,
    get_staff_role_badge_class,
    get_staff_role_label,
)

register = template.Library()


@register.simple_tag
def localized(obj, field_prefix):
    """Return `<field_prefix>_ar` when Arabic is active, otherwise `<field_prefix>_en`."""
    if obj is None:
        return ""
    lang = get_language() or "en"
    suffix = "ar" if lang.startswith("ar") else "en"
    value = getattr(obj, f"{field_prefix}_{suffix}", "")
    if value:
        return value
    fallback_suffix = "en" if suffix == "ar" else "ar"
    return getattr(obj, f"{field_prefix}_{fallback_suffix}", "")


@register.filter
def currency(amount):
    """Format decimal price with localized EGP / ج.م label."""
    if amount is None:
        amount = 0
    lang = get_language() or "en"
    label = "ج.م" if lang.startswith("ar") else "EGP"
    return f"{amount:.2f} {label}"


@register.filter
def order_status_label(status_code):
    """Return localized display label for an Order.Status value."""
    return get_order_status_label(status_code)


@register.filter
def order_status_icon(status_code):
    """Return Bootstrap Icon class for an Order.Status value."""
    return get_order_status_icon(status_code)


@register.filter
def payment_method_label(method_code):
    """Return localized display label for an Order.PaymentMethod value."""
    return get_payment_method_label(method_code)


@register.filter
def staff_role_label(role_code):
    """Return localized display label for an AdminProfile.Role value."""
    return get_staff_role_label(role_code)


@register.filter
def staff_role_badge_class(role_code):
    """Return CSS badge modifier class for an AdminProfile.Role value."""
    return get_staff_role_badge_class(role_code)
