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

    def test_admin_can_create_coming_soon_product_and_storefront_shows_badge_without_cart(self):
        from django.contrib.auth import get_user_model
        from apps.accounts.models import AdminProfile

        User = get_user_model()
        admin_user = User.objects.create_user(
            username="prod_admin",
            email="prod_admin@laylafarm.example",
            password="StrongPass123!Change",
            is_staff=True,
            is_active=True,
        )
        AdminProfile.objects.create(
            user=admin_user,
            role=AdminProfile.Role.ADMIN,
            can_manage_products=True,
        )

        # 1. Admin creates a product marked Coming Soon via dashboard form
        self.client.force_login(admin_user)
        res_create = self.client.post(
            reverse("dashboard:product_create"),
            {
                "category": self.category.pk,
                "unit": self.unit.pk,
                "sku": "HONEY-CS-1",
                "name_en": "Sinai Sidr Honey",
                "name_ar": "عسل سدر سيناء",
                "description_en": "Harvesting soon in Nuweiba.",
                "description_ar": "حصاد قريب في نويبع.",
                "price": "350.00",
                "stock_quantity": "0",
                "is_active": "on",
                "is_coming_soon": "on",
            },
            HTTP_HOST="localhost",
        )
        self.assertEqual(res_create.status_code, 302)
        cs_prod = Product.objects.get(sku="HONEY-CS-1")
        self.assertTrue(cs_prod.is_coming_soon)
        self.assertFalse(cs_prod.is_available)

        # Even if stock > 0, is_coming_soon keeps is_available False
        cs_prod.stock_quantity = 10
        cs_prod.save(update_fields=["stock_quantity"])
        self.assertFalse(cs_prod.is_available)

        # 2. Dashboard filter & status pill work in EN and AR
        dash_en = self.client.get("/en/dashboard/products/?status=coming_soon", HTTP_HOST="localhost")
        self.assertEqual(dash_en.status_code, 200)
        self.assertContains(dash_en, "Sinai Sidr Honey")
        self.assertContains(dash_en, "Coming Soon")

        dash_ar = self.client.get("/ar/dashboard/products/?status=coming_soon", HTTP_HOST="localhost")
        self.assertEqual(dash_ar.status_code, 200)
        self.assertContains(dash_ar, "عسل سدر سيناء")
        self.assertContains(dash_ar, "قريبًا")

        # 3. Public shop shows Coming Soon badge, hides Add to cart, excludes from ?available=1
        self.client.logout()
        shop_en = self.client.get("/en/shop/", HTTP_HOST="localhost")
        self.assertContains(shop_en, "Sinai Sidr Honey")
        self.assertContains(shop_en, "Coming Soon")

        shop_avail = self.client.get("/en/shop/?available=1", HTTP_HOST="localhost")
        self.assertNotContains(shop_avail, "Sinai Sidr Honey")
        self.assertContains(shop_avail, "Organic Kale")

        detail_en = self.client.get(f"/en/shop/product/{cs_prod.slug}/", HTTP_HOST="localhost")
        self.assertContains(detail_en, "Coming Soon")
        self.assertNotContains(detail_en, f'/cart/add/{cs_prod.pk}/')

        detail_ar = self.client.get(f"/ar/shop/product/{cs_prod.slug}/", HTTP_HOST="localhost")
        self.assertContains(detail_ar, "قريبًا")
        self.assertNotContains(detail_ar, f'/cart/add/{cs_prod.pk}/')
