from django.contrib.sitemaps import Sitemap
from django.urls import reverse

from apps.catalog.models import Product
from apps.core.models import CmsPage


class StaticPublicSitemap(Sitemap):
    """Indexable static storefront pages rendered across both EN and AR without hardcoding a domain."""

    i18n = True
    changefreq = "weekly"

    def items(self):
        pages = ["core:home"]
        if CmsPage.objects.filter(slug="about", is_published=True).exists():
            pages.append("core:about")
        pages.extend(["catalog:product_list", "core:privacy"])
        return pages

    def location(self, item):
        return reverse(item)

    def priority(self, item):
        if item == "core:home":
            return 1.0
        if item == "catalog:product_list":
            return 0.9
        return 0.4


class ProductSitemap(Sitemap):
    """Active organic products inside active categories across both EN and AR."""

    i18n = True
    changefreq = "daily"
    priority = 0.8

    def items(self):
        return Product.objects.filter(is_active=True, category__is_active=True).order_by(
            "-updated_at", "pk"
        )

    def lastmod(self, obj):
        return obj.updated_at

    def location(self, obj):
        return reverse("catalog:product_detail", kwargs={"slug": obj.slug})
