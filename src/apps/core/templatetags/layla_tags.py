from django import template
from django.utils.translation import get_language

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
