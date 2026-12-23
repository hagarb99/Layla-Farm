import re

from django.conf import settings
from django.db import OperationalError, ProgrammingError
from django.templatetags.static import static
from django.urls import translate_url
from django.utils.translation import get_language

from apps.accounts.services import get_admin_profile
from apps.core.models import CmsPage, SiteSettings
from apps.customers.services import get_customer_profile

_LANG_PREFIX_RE = re.compile(r"^/(?:en|ar)(?=/|$)")
_NOINDEX_PREFIXES = (
    "/account/",
    "/cart/",
    "/checkout/",
    "/order/",
    "/dashboard/",
    "/django-admin/",
)


def _is_noindex_path(path):
    stripped = _LANG_PREFIX_RE.sub("", path or "/") or "/"
    return any(stripped.startswith(prefix) for prefix in _NOINDEX_PREFIXES)


def site_context(request):
    """Provide global brand, currency, cart count, staff RBAC profile, customer profile, and SEO context."""
    lang = get_language() or "en"
    is_ar = lang.startswith("ar")
    cart = request.session.get("cart", {})
    cart_count = sum(int(item.get("quantity", 0)) for item in cart.values()) if isinstance(cart, dict) else 0
    user = getattr(request, "user", None)
    admin_profile = get_admin_profile(user)
    customer_profile = get_customer_profile(user)

    path = getattr(request, "path", "/") or "/"
    seo_noindex = _is_noindex_path(path)
    seo_canonical_url = ""
    seo_hreflang_en_url = ""
    seo_hreflang_ar_url = ""
    if not seo_noindex and hasattr(request, "build_absolute_uri"):
        seo_canonical_url = request.build_absolute_uri(path)
        en_path = translate_url(path, "en") or path
        ar_path = translate_url(path, "ar") or path
        seo_hreflang_en_url = request.build_absolute_uri(en_path)
        seo_hreflang_ar_url = request.build_absolute_uri(ar_path)

    seo_default_og_image = (
        request.build_absolute_uri(static("images/brand/layla-farm-logo.png"))
        if hasattr(request, "build_absolute_uri")
        else ""
    )

    try:
        cms_site_settings = SiteSettings.objects.first()
        about_page_nav = CmsPage.objects.filter(slug="about", is_published=True).first()
    except (OperationalError, ProgrammingError):
        cms_site_settings = None
        about_page_nav = None

    wa_number = (
        (cms_site_settings.whatsapp_number or "").strip()
        if cms_site_settings
        else ""
    ) or getattr(settings, "LAYLA_WHATSAPP_NUMBER", "201061015541")
    wa_display = (
        (cms_site_settings.whatsapp_display or "").strip()
        if cms_site_settings
        else ""
    ) or getattr(settings, "LAYLA_WHATSAPP_DISPLAY", "+20 106 101 5541")

    return {
        "IS_AR": is_ar,
        "CURRENCY_LABEL": "ج.م" if is_ar else "EGP",
        "WHATSAPP_NUMBER": wa_number,
        "WHATSAPP_DISPLAY": wa_display,
        "SITE_SETTINGS": cms_site_settings,
        "ABOUT_PAGE_PUBLISHED": bool(about_page_nav),
        "ABOUT_IN_NAV": bool(about_page_nav and about_page_nav.show_in_nav),
        "ABOUT_IN_FOOTER": bool(about_page_nav and about_page_nav.show_in_footer),
        "CART_ITEM_COUNT": cart_count,
        "ADMIN_PROFILE": admin_profile,
        "CUSTOMER_PROFILE": customer_profile,
        "SEO_NOINDEX": seo_noindex,
        "SEO_CANONICAL_URL": seo_canonical_url,
        "SEO_HREFLANG_EN_URL": seo_hreflang_en_url,
        "SEO_HREFLANG_AR_URL": seo_hreflang_ar_url,
        "SEO_DEFAULT_OG_IMAGE": seo_default_og_image,
    }
