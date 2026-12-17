from django.conf import settings
from django.utils.translation import get_language

from apps.accounts.services import get_admin_profile
from apps.customers.services import get_customer_profile


def site_context(request):
    """Provide global brand, currency, cart count, staff RBAC profile, and customer profile context."""
    lang = get_language() or "en"
    is_ar = lang.startswith("ar")
    cart = request.session.get("cart", {})
    cart_count = sum(int(item.get("quantity", 0)) for item in cart.values()) if isinstance(cart, dict) else 0
    user = getattr(request, "user", None)
    admin_profile = get_admin_profile(user)
    customer_profile = get_customer_profile(user)
    return {
        "IS_AR": is_ar,
        "CURRENCY_LABEL": "ج.م" if is_ar else "EGP",
        "WHATSAPP_NUMBER": getattr(settings, "LAYLA_WHATSAPP_NUMBER", "201061015541"),
        "WHATSAPP_DISPLAY": getattr(settings, "LAYLA_WHATSAPP_DISPLAY", "+20 106 101 5541"),
        "CART_ITEM_COUNT": cart_count,
        "ADMIN_PROFILE": admin_profile,
        "CUSTOMER_PROFILE": customer_profile,
    }
