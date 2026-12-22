from django.utils.translation import get_language


ORDER_STATUS_LABELS = {
    "pending": ("Pending Confirmation", "قيد التأكيد"),
    "confirmed": ("Confirmed", "تم التأكيد"),
    "out_for_delivery": ("Out for Delivery", "جاري التوصيل"),
    "delivered": ("Delivered", "تم التوصيل"),
    "cancelled": ("Cancelled", "ملغي"),
}

ORDER_STATUS_ICONS = {
    "pending": "bi-clock",
    "confirmed": "bi-check2-circle",
    "out_for_delivery": "bi-truck",
    "delivered": "bi-bag-check-fill",
    "cancelled": "bi-x-circle",
}

PAYMENT_METHOD_LABELS = {
    "cod": ("Cash on Delivery", "الدفع عند الاستلام"),
}

STAFF_ROLE_LABELS = {
    "super_admin": ("Super Admin", "مدير عام"),
    "admin": ("Admin", "مشرف"),
    "assistant": ("Assistant", "مساعد"),
}

STAFF_ROLE_BADGE_CLASSES = {
    "super_admin": "lf-role-super",
    "admin": "lf-role-admin",
    "assistant": "lf-role-assistant",
}


def is_arabic_lang(lang=None):
    code = lang if lang is not None else get_language()
    return str(code or "en").startswith("ar")


def _pick_label(mapping, code, lang=None):
    pair = mapping.get(code)
    if not pair:
        return str(code or "")
    return pair[1] if is_arabic_lang(lang) else pair[0]


def get_order_status_label(status_code, lang=None):
    """Return bilingual display label for an Order.Status code without modifying models."""
    return _pick_label(ORDER_STATUS_LABELS, status_code, lang=lang)


def get_order_status_icon(status_code):
    """Return Bootstrap Icon class for an Order.Status code."""
    return ORDER_STATUS_ICONS.get(status_code, "bi-circle")


def get_order_status_choices(lang=None):
    """Return (value, localized_label) pairs preserving stored Order.Status values."""
    return [(code, get_order_status_label(code, lang=lang)) for code in ORDER_STATUS_LABELS]


def get_payment_method_label(method_code, lang=None):
    """Return bilingual display label for an Order.PaymentMethod code without modifying models."""
    return _pick_label(PAYMENT_METHOD_LABELS, method_code, lang=lang)


def get_staff_role_label(role_code, lang=None):
    """Return bilingual display label for an AdminProfile.Role code without modifying models."""
    return _pick_label(STAFF_ROLE_LABELS, role_code, lang=lang)


def get_staff_role_badge_class(role_code):
    """Return CSS badge modifier class for an AdminProfile.Role code."""
    return STAFF_ROLE_BADGE_CLASSES.get(role_code, "lf-role-assistant")


def get_staff_role_choices(allowed_roles=None, lang=None):
    """Return (value, localized_label) pairs preserving stored AdminProfile.Role values."""
    allowed_set = set(allowed_roles) if allowed_roles is not None else None
    return [
        (code, get_staff_role_label(code, lang=lang))
        for code in STAFF_ROLE_LABELS
        if allowed_set is None or code in allowed_set
    ]
