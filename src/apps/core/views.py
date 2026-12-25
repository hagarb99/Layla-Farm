from django.db import connection
from django.db.models import Prefetch
from django.http import HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404, render
from django.urls import reverse
from django.utils.translation import get_language

from apps.catalog.models import Category, Product
from apps.core.models import CmsPage, PageSection, SectionItem


def setup_home(request):
    """Storefront landing page showcasing Layla Farm story, volunteer camp, categories, featured products, and previews."""
    categories = Category.objects.filter(is_active=True)[:6]
    featured_products = (
        Product.objects.select_related("category", "unit")
        .filter(is_active=True, category__is_active=True)
        .order_by("is_coming_soon", "-stock_quantity", "-created_at")[:8]
    )
    lang = (get_language() or "en").lower()
    is_ar = lang.startswith("ar")
    volunteer_camp_section = (
        PageSection.objects.select_related("page")
        .prefetch_related(
            Prefetch(
                "items",
                queryset=SectionItem.objects.filter(is_published=True).order_by("display_order", "id"),
                to_attr="published_items",
            )
        )
        .filter(
            page__slug="home",
            page__is_published=True,
            section_key="farm-camp-volunteers",
            is_published=True,
        )
        .first()
    )
    if volunteer_camp_section is not None:
        volunteer_camp_wa_text = (
            "مرحبًا مزرعة ليلى، أود الحجز أو الاستفسار عن معسكر المتطوعين (Farm Camp for Volunteers)."
            if is_ar
            else "Hello Layla Farm, I would like to book or ask about the Farm Camp for Volunteers."
        )
    else:
        volunteer_camp_wa_text = ""

    return render(
        request,
        "public/home.html",
        {
            "categories": categories,
            "featured_products": featured_products,
            "volunteer_camp_section": volunteer_camp_section,
            "volunteer_camp_wa_text": volunteer_camp_wa_text,
        },
    )


def about_page(request):
    """Public CMS-managed About Us page (Who We Are, Vision/Mission, Values, Farming & R&D)."""
    page = get_object_or_404(CmsPage, slug="about", is_published=True)
    sections = list(
        page.sections.filter(is_published=True)
        .prefetch_related(
            Prefetch(
                "items",
                queryset=SectionItem.objects.filter(is_published=True).order_by("display_order", "id"),
            )
        )
        .order_by("display_order", "id")
    )
    return render(
        request,
        "public/about.html",
        {
            "cms_page": page,
            "sections": sections,
        },
    )


def health_check(request):
    """Verify Django runtime and active database connectivity."""
    with connection.cursor() as cursor:
        cursor.execute("SELECT 1")
    return JsonResponse(
        {
            "status": "ok",
            "database_vendor": connection.vendor,
        }
    )


def privacy_policy(request):
    """Placeholder bilingual Privacy Policy page (to be updated with client-approved copy)."""
    return render(request, "public/privacy.html")


def robots_txt(request):
    """
    Serve robots.txt dynamically using the incoming request host (never hardcoding a domain),
    excluding account, cart, checkout, order, dashboard, and admin routes from indexing.
    """
    sitemap_url = request.build_absolute_uri(reverse("sitemap"))
    lines = [
        "User-agent: *",
        "Disallow: /en/account/",
        "Disallow: /ar/account/",
        "Disallow: /en/cart/",
        "Disallow: /ar/cart/",
        "Disallow: /en/checkout/",
        "Disallow: /ar/checkout/",
        "Disallow: /en/order/",
        "Disallow: /ar/order/",
        "Disallow: /en/dashboard/",
        "Disallow: /ar/dashboard/",
        "Disallow: /en/django-admin/",
        "Disallow: /ar/django-admin/",
        "Disallow: /i18n/",
        "Allow: /",
        f"Sitemap: {sitemap_url}",
    ]
    return HttpResponse("\n".join(lines) + "\n", content_type="text/plain; charset=utf-8")
