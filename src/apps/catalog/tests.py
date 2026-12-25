from decimal import Decimal

from django.test import TestCase
from django.urls import reverse

from apps.catalog.models import Category, MeasurementUnit, Product


class CatalogModelAndStorefrontTests(TestCase):
    def setUp(self):
        self.category = Category.objects.create(name_en="Leafy Greens", name_ar="خضروات ورقية")
        self.unit = MeasurementUnit.objects.create(
            name_en="Bunch", name_ar="حزمة", symbol_en="bunch", symbol_ar="حزمة"
        )
        self.in_stock = Product.objects.create(
            category=self.category,
            unit=self.unit,
            name_en="Organic Kale",
            name_ar="كيل عضوي",
            price=Decimal("45.00"),
            stock_quantity=5,
            is_active=True,
        )
        self.out_of_stock = Product.objects.create(
            category=self.category,
            unit=self.unit,
            name_en="Sold Out Mint",
            name_ar="نعناع غير متاح",
            price=Decimal("20.00"),
            stock_quantity=0,
            is_active=True,
        )

    def test_product_availability_follows_stock_quantity(self):
        self.assertTrue(self.in_stock.is_available)
        self.assertFalse(self.out_of_stock.is_available)

    def test_storefront_renders_egp_in_english_and_arabic(self):
        res_en = self.client.get(reverse("catalog:product_list"), HTTP_HOST="localhost")
        self.assertEqual(res_en.status_code, 200)
        self.assertContains(res_en, "45.00 EGP")
        self.assertContains(res_en, "Organic Kale")

        res_ar = self.client.get("/ar/shop/", HTTP_HOST="localhost")
        self.assertEqual(res_ar.status_code, 200)
        self.assertContains(res_ar, "45.00 ج.م")
        self.assertContains(res_ar, "كيل عضوي")

    def test_home_screen_renders_story_pillars_and_previews_bilingually(self):
        res_en = self.client.get("/en/", HTTP_HOST="localhost")
        self.assertEqual(res_en.status_code, 200)
        self.assertContains(res_en, "Organic • Volunteering • Community")
        self.assertContains(res_en, "Fresh from Nuweiba")
        self.assertContains(res_en, "Women Empowerment")
        self.assertContains(res_en, "Coming Soon")

        res_ar = self.client.get("/ar/", HTTP_HOST="localhost")
        self.assertEqual(res_ar.status_code, 200)
        self.assertContains(res_ar, "عضوية • تطوع • مجتمع")
        self.assertContains(res_ar, "طازجة من نويبع")
        self.assertContains(res_ar, "تمكين المرأة")
        self.assertContains(res_ar, "قريبًا")

    def test_shop_pagination_preserves_active_filters(self):
        for idx in range(14):
            Product.objects.create(
                category=self.category,
                unit=self.unit,
                name_en=f"Organic Herb {idx}",
                name_ar=f"عشب عضوي {idx}",
                price=Decimal("25.00"),
                stock_quantity=3,
                is_active=True,
            )
        res = self.client.get(
            f"/en/shop/?category={self.category.slug}&q=Organic&available=1&page=2",
            HTTP_HOST="localhost",
        )
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.context["page_obj"].number, 2)
        self.assertContains(res, f"category={self.category.slug}")
        self.assertContains(res, "q=Organic")
        self.assertContains(res, "available=1")
        self.assertContains(res, "page=1")
