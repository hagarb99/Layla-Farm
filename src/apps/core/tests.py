from decimal import Decimal
from pathlib import Path

from django.conf import settings
from django.contrib.auth import get_user_model
from django.db import connection
from django.template import loader
from django.test import Client, RequestFactory, TestCase, override_settings
from django.test.utils import CaptureQueriesContext
from django.views.defaults import server_error

from apps.catalog.models import Category, MeasurementUnit, Product
from apps.customers.services import register_customer
from apps.orders.models import Order

User = get_user_model()


@override_settings(DEBUG=False, ALLOWED_HOSTS=["localhost", "testserver"])
class ErrorPagesPhase5A3Tests(TestCase):
    def setUp(self):
        self.customer = register_customer(
            email="err_cust@example.com",
            password="StrongPass!123",
            full_name="Error Tester",
            phone="01061015541",
        )

    def test_404_page_en_and_ar_with_debug_false_hides_internals(self):
        res_en = self.client.get("/en/no-such-layla-page/", HTTP_HOST="localhost")
        self.assertEqual(res_en.status_code, 404)
        self.assertContains(res_en, 'dir="ltr"', status_code=404)
        self.assertContains(res_en, "We couldn't find that page", status_code=404)
        self.assertNotContains(res_en, "Resolver404", status_code=404)
        self.assertNotContains(res_en, "Traceback", status_code=404)

        res_ar = self.client.get("/ar/no-such-layla-page/", HTTP_HOST="localhost")
        self.assertEqual(res_ar.status_code, 404)
        self.assertContains(res_ar, 'dir="rtl"', status_code=404)
        self.assertContains(res_ar, "لم نتمكن من العثور على هذه الصفحة", status_code=404)
        self.assertNotContains(res_ar, "Resolver404", status_code=404)

    def test_403_page_en_and_ar_with_debug_false_hides_exception_details(self):
        self.client.force_login(self.customer.user)

        res_en = self.client.get("/en/dashboard/", HTTP_HOST="localhost")
        self.assertEqual(res_en.status_code, 403)
        self.assertContains(res_en, 'dir="ltr"', status_code=403)
        self.assertContains(res_en, "You don't have permission to view this page", status_code=403)
        self.assertNotContains(res_en, "Administrator access required", status_code=403)

        res_ar = self.client.get("/ar/dashboard/", HTTP_HOST="localhost")
        self.assertEqual(res_ar.status_code, 403)
        self.assertContains(res_ar, 'dir="rtl"', status_code=403)
        self.assertContains(res_ar, "لا تملك صلاحية الوصول لهذه الصفحة", status_code=403)
        self.assertNotContains(res_ar, "Administrator access required", status_code=403)

    def test_403_csrf_page_en_and_ar_with_debug_false_hides_reason(self):
        csrf_client = Client(enforce_csrf_checks=True)

        res_en = csrf_client.post(
            "/en/account/login/",
            {"email": "err_cust@example.com", "password": "StrongPass!123"},
            HTTP_HOST="localhost",
        )
        self.assertEqual(res_en.status_code, 403)
        self.assertContains(res_en, 'dir="ltr"', status_code=403)
        self.assertContains(res_en, "Form security verification expired", status_code=403)
        self.assertNotContains(res_en, "CSRF cookie not set", status_code=403)

        res_ar = csrf_client.post(
            "/ar/account/login/",
            {"email": "err_cust@example.com", "password": "StrongPass!123"},
            HTTP_HOST="localhost",
        )
        self.assertEqual(res_ar.status_code, 403)
        self.assertContains(res_ar, 'dir="rtl"', status_code=403)
        self.assertContains(res_ar, "تعذر التحقق من أمان الطلب", status_code=403)
        self.assertNotContains(res_ar, "CSRF cookie not set", status_code=403)

    def test_500_page_is_completely_self_contained_with_zero_queries_and_bilingual(self):
        template_path = Path(settings.BASE_DIR) / "templates" / "500.html"
        raw_source = template_path.read_text(encoding="utf-8")
        self.assertNotIn("{{", raw_source)
        self.assertNotIn("{%", raw_source)

        req = RequestFactory().get("/ar/simulated-error/")
        with CaptureQueriesContext(connection) as ctx:
            rendered = loader.get_template("500.html").render()
            res = server_error(req)

        self.assertEqual(len(ctx), 0)
        self.assertEqual(res.status_code, 500)
        self.assertIn("Something went wrong on our side", rendered)
        self.assertIn("حدث خطأ مؤقت من جانبنا", rendered)
        self.assertIn('lang="ar" dir="rtl"', rendered)
        self.assertIn("https://wa.me/201061015541", rendered)


@override_settings(ALLOWED_HOSTS=["localhost", "laylafarm.example", "testserver"])
class SeoPhase5BTests(TestCase):
    def setUp(self):
        self.cat_active = Category.objects.create(
            name_en="Organic Herbs", name_ar="أعشاب عضوية", is_active=True
        )
        self.cat_inactive = Category.objects.create(
            name_en="Hidden Cat", name_ar="قسم مخفي", is_active=False
        )
        self.unit = MeasurementUnit.objects.create(
            name_en="Jar", name_ar="برطمان", symbol_en="jar", symbol_ar="برطمان"
        )
        self.prod_active = Product.objects.create(
            category=self.cat_active,
            unit=self.unit,
            name_en="Sinai Wild Honey",
            name_ar="عسل سيناء البري",
            price=Decimal("220.00"),
            stock_quantity=8,
            is_active=True,
        )
        self.prod_inactive = Product.objects.create(
            category=self.cat_active,
            unit=self.unit,
            name_en="Inactive Crop",
            name_ar="محصول غير نشط",
            price=Decimal("50.00"),
            stock_quantity=3,
            is_active=False,
        )
        self.prod_hidden_cat = Product.objects.create(
            category=self.cat_inactive,
            unit=self.unit,
            name_en="Hidden Category Item",
            name_ar="عنصر بقسم مخفي",
            price=Decimal("40.00"),
            stock_quantity=2,
            is_active=True,
        )
        self.customer = register_customer(
            email="seo_cust@example.com",
            password="StrongPass!123",
            full_name="SEO Tester",
            phone="01061015541",
        )
        self.staff = User.objects.create_superuser(
            username="seo_super", email="seosuper@example.com", password="StrongPass!123"
        )
        self.order = Order.objects.create(
            customer=self.customer.user,
            customer_name="SEO Tester",
            customer_phone="+201061015541",
            delivery_address="Nuweiba",
            total_amount=Decimal("220.00"),
        )

    def test_robots_txt_exclusions_and_dynamic_sitemap_host(self):
        res = self.client.get("/robots.txt", HTTP_HOST="laylafarm.example")
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res["Content-Type"], "text/plain; charset=utf-8")
        body = res.content.decode("utf-8")
        for disallowed in (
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
        ):
            self.assertIn(disallowed, body)
        self.assertIn("Sitemap: http://laylafarm.example/sitemap.xml", body)

    def test_sitemap_xml_lists_bilingual_public_urls_and_excludes_private_or_inactive(self):
        res = self.client.get("/sitemap.xml", HTTP_HOST="laylafarm.example")
        self.assertEqual(res.status_code, 200)
        xml = res.content.decode("utf-8")
        self.assertIn("http://laylafarm.example/en/", xml)
        self.assertIn("http://laylafarm.example/ar/", xml)
        self.assertIn("http://laylafarm.example/en/shop/", xml)
        self.assertIn("http://laylafarm.example/ar/shop/", xml)
        self.assertIn(f"http://laylafarm.example/en/shop/product/{self.prod_active.slug}/", xml)
        self.assertIn(f"http://laylafarm.example/ar/shop/product/{self.prod_active.slug}/", xml)

        self.assertNotIn(self.prod_inactive.slug, xml)
        self.assertNotIn(self.prod_hidden_cat.slug, xml)
        for private_seg in ("/account/", "/cart/", "/checkout/", "/order/", "/dashboard/"):
            self.assertNotIn(private_seg, xml)

    def test_public_pages_render_dynamic_meta_og_canonical_hreflang_and_no_analytics(self):
        for url, expected_lang in (
            ("/en/", "en_US"),
            ("/ar/", "ar_EG"),
            ("/en/shop/", "en_US"),
            (f"/en/shop/product/{self.prod_active.slug}/", "en_US"),
            (f"/ar/shop/product/{self.prod_active.slug}/", "ar_EG"),
            ("/ar/privacy/", "ar_EG"),
        ):
            res = self.client.get(url, HTTP_HOST="laylafarm.example")
            self.assertEqual(res.status_code, 200, url)
            html = res.content.decode("utf-8")
            self.assertIn('<meta name="robots" content="index, follow">', html, url)
            self.assertIn('<meta name="description"', html, url)
            self.assertIn('property="og:title"', html, url)
            self.assertIn('property="og:description"', html, url)
            self.assertIn(f'property="og:locale" content="{expected_lang}"', html, url)
            self.assertIn(f'<link rel="canonical" href="http://laylafarm.example{url}">', html, url)
            self.assertIn('hreflang="en" href="http://laylafarm.example/en/', html, url)
            self.assertIn('hreflang="ar" href="http://laylafarm.example/ar/', html, url)
            self.assertIn('hreflang="x-default" href="http://laylafarm.example/en/', html, url)
            self.assertNotIn("googletagmanager", html.lower())
            self.assertNotIn("gtag(", html)

    def test_account_cart_checkout_order_and_dashboard_pages_are_noindex(self):
        # Anonymous & cart & checkout & staff login
        self.client.post(f"/en/cart/add/{self.prod_active.pk}/", {"quantity": 1}, HTTP_HOST="laylafarm.example")
        for url in (
            "/en/account/login/",
            "/ar/account/register/",
            "/en/cart/",
            "/en/checkout/",
            "/en/dashboard/login/",
        ):
            res = self.client.get(url, HTTP_HOST="laylafarm.example")
            self.assertEqual(res.status_code, 200, url)
            self.assertContains(res, '<meta name="robots" content="noindex, nofollow">')
            self.assertNotContains(res, '<link rel="canonical"')
            self.assertNotContains(res, 'hreflang=')

        # Logged-in customer account + order confirmation
        self.client.force_login(self.customer.user)
        for url in (
            "/en/account/",
            "/ar/account/orders/",
            f"/en/order/{self.order.order_number}/",
        ):
            res = self.client.get(url, HTTP_HOST="laylafarm.example")
            self.assertEqual(res.status_code, 200, url)
            self.assertContains(res, '<meta name="robots" content="noindex, nofollow">')
            self.assertNotContains(res, '<link rel="canonical"')

        # Logged-in staff dashboard
        self.client.force_login(self.staff)
        res_dash = self.client.get("/en/dashboard/", HTTP_HOST="laylafarm.example")
        self.assertEqual(res_dash.status_code, 200)
        self.assertContains(res_dash, '<meta name="robots" content="noindex, nofollow">')
