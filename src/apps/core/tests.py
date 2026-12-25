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


class CmsBaseAndAboutPhaseW1Tests(TestCase):
    def setUp(self):
        User = get_user_model()
        from apps.accounts.models import AdminProfile
        from apps.accounts.services import create_team_member, get_admin_profile
        from apps.customers.models import CustomerProfile

        self.super_user = User.objects.create_superuser(
            username="cms_super", email="cms_super@example.com", password="StrongPass!123"
        )
        self.super_profile = get_admin_profile(self.super_user)
        self.admin_cms = create_team_member(
            actor_profile=self.super_profile,
            username="cms_admin_yes",
            email="cms_yes@example.com",
            first_name="CMS",
            last_name="Admin",
            password="StrongPass!123",
            role=AdminProfile.Role.ADMIN,
            permissions={"can_manage_cms": True},
        ).user
        self.admin_no_cms = create_team_member(
            actor_profile=self.super_profile,
            username="cms_admin_no",
            email="cms_no@example.com",
            first_name="NoCMS",
            last_name="Admin",
            password="StrongPass!123",
            role=AdminProfile.Role.ADMIN,
            permissions={"can_manage_products": True, "can_manage_cms": False},
        ).user
        self.asst_cms = create_team_member(
            actor_profile=self.super_profile,
            username="cms_asst_yes",
            email="cms_asst_yes@example.com",
            first_name="CMS",
            last_name="Asst",
            password="StrongPass!123",
            role=AdminProfile.Role.ASSISTANT,
            permissions={"can_manage_cms": True},
        ).user
        self.asst_no_cms = create_team_member(
            actor_profile=self.super_profile,
            username="cms_asst_no",
            email="cms_asst_no@example.com",
            first_name="NoCMS",
            last_name="Asst",
            password="StrongPass!123",
            role=AdminProfile.Role.ASSISTANT,
            permissions={"can_manage_orders": True, "can_manage_cms": False},
        ).user
        self.customer = CustomerProfile.objects.create(
            user=User.objects.create_user(
                username="cms_cust",
                email="cms_cust@example.com",
                password="StrongPass!123",
                is_staff=False,
            ),
            phone="+201061015541",
        )

    def test_seed_uses_exact_brief_text_and_never_overwrites_dashboard_edits(self):
        from django.apps import apps as django_apps
        from apps.core.cms_seed import seed_cms_defaults
        from apps.core.models import CmsPage, PageSection, SiteSettings

        settings_obj = SiteSettings.objects.first()
        self.assertIsNotNone(settings_obj)
        self.assertTrue(settings_obj.has_pending_placeholders)

        about = CmsPage.objects.get(slug="about")
        self.assertTrue(about.is_published)
        who = PageSection.objects.get(page=about, section_key="who-we-are")
        self.assertIn(
            "مزرعة ليلي هي مساحة زراعية وبيئية وتعليمية في قلب طبيعة نويبع بجنوب سيناء",
            who.body_ar,
        )
        self.assertIn("Layla Farm is an agricultural, environmental, and educational space", who.body_en)

        # Simulate dashboard edit & re-run seed -> MUST preserve edits!
        who.heading_en = "Custom Edited Story"
        who.save()
        settings_obj.site_name_en = "Layla Farm Nuweiba"
        settings_obj.save()

        seed_cms_defaults(django_apps)

        who.refresh_from_db()
        settings_obj.refresh_from_db()
        self.assertEqual(who.heading_en, "Custom Edited Story")
        self.assertEqual(settings_obj.site_name_en, "Layla Farm Nuweiba")

    def test_cms_rbac_sidebar_and_subset_delegation(self):
        from apps.accounts.models import AdminProfile
        from apps.core.models import CmsPage

        about = CmsPage.objects.get(slug="about")
        cms_urls = [
            "/en/dashboard/cms/settings/",
            "/en/dashboard/cms/pages/",
            f"/en/dashboard/cms/pages/{about.pk}/edit/",
            f"/en/dashboard/cms/pages/{about.pk}/sections/",
        ]

        # Anonymous -> redirect
        for u in cms_urls:
            self.assertEqual(self.client.get(u, HTTP_HOST="localhost").status_code, 302)

        # Customer & unauthorized staff -> 403 + hidden sidebar group
        for actor in (self.customer.user, self.admin_no_cms, self.asst_no_cms):
            self.client.force_login(actor)
            for u in cms_urls:
                self.assertEqual(self.client.get(u, HTTP_HOST="localhost").status_code, 403, u)
            if actor.is_staff:
                over = self.client.get("/en/dashboard/", HTTP_HOST="localhost")
                self.assertNotContains(over, "/en/dashboard/cms/pages/")
                self.assertNotContains(over, "Website Content")

        # Authorized staff -> 200 + visible sidebar group & placeholder flags
        for actor in (self.super_user, self.admin_cms, self.asst_cms):
            self.client.force_login(actor)
            over = self.client.get("/ar/dashboard/", HTTP_HOST="localhost")
            self.assertContains(over, "محتوى الموقع")
            res_list = self.client.get("/en/dashboard/cms/pages/", HTTP_HOST="localhost")
            self.assertEqual(res_list.status_code, 200)
            self.assertContains(res_list, "[Placeholder]")
            res_set = self.client.get("/ar/dashboard/cms/settings/", HTTP_HOST="localhost")
            self.assertEqual(res_set.status_code, 200)
            self.assertContains(res_set, "[محتوى مؤقت]")

        # Subset rule on team create: Admin WITHOUT can_manage_cms cannot grant it via crafted POST
        self.client.force_login(self.admin_no_cms)
        res_team_form = self.client.get("/en/dashboard/team/create/", HTTP_HOST="localhost")
        self.assertNotContains(res_team_form, "Can manage Website Content")
        self.client.post(
            "/en/dashboard/team/create/",
            {
                "username": "sneaky_cms",
                "email": "sneaky@example.com",
                "password": "StrongPass!123",
                "role": AdminProfile.Role.ASSISTANT,
                "is_active": "on",
                "can_manage_cms": "on",
            },
            HTTP_HOST="localhost",
        )
        self.assertFalse(User.objects.filter(username="sneaky_cms").exists())

        # Admin WITH can_manage_cms CAN grant it to an Assistant
        self.client.force_login(self.admin_cms)
        res_ok = self.client.post(
            "/en/dashboard/team/create/",
            {
                "username": "valid_cms_asst",
                "email": "valid_cms_asst@example.com",
                "password": "StrongPass!123",
                "role": AdminProfile.Role.ASSISTANT,
                "is_active": "on",
                "can_manage_cms": "on",
            },
            HTTP_HOST="localhost",
        )
        self.assertEqual(res_ok.status_code, 302)
        self.assertTrue(
            User.objects.get(username="valid_cms_asst").admin_profile.has_module_permission("can_manage_cms")
        )

    def test_about_page_bilingual_rendering_nav_footer_and_unpublished_hiding(self):
        from apps.core.models import CmsPage

        # Published About works in EN & AR, and appears in nav, footer, and sitemap
        res_en = self.client.get("/en/about/", HTTP_HOST="localhost")
        self.assertEqual(res_en.status_code, 200)
        self.assertContains(res_en, "About Layla Farm")
        self.assertContains(
            res_en,
            "Layla Farm is an organic learning farm in Nuweiba. We grow vegetables, medicinal and aromatic plants, welcome volunteers, and support our local community.",
        )
        self.assertContains(res_en, "Who We Are")
        self.assertContains(res_en, "lf-about-vision-band")
        self.assertContains(res_en, "lf-about-mission-prose")
        self.assertContains(res_en, "lf-about-values-grid")
        self.assertContains(res_en, "Sustainable Agriculture")
        self.assertContains(res_en, "Privacy Policy")
        self.assertContains(res_en, 'href="/en/about/"')
        for unwanted in ("01 ·", "02 ·", "03 ·", "04 ·"):
            self.assertNotContains(res_en, unwanted)

        res_ar = self.client.get("/ar/about/", HTTP_HOST="localhost")
        self.assertEqual(res_ar.status_code, 200)
        self.assertContains(res_ar, 'dir="rtl"')
        self.assertContains(res_ar, "من نحن")
        self.assertContains(
            res_ar,
            "مزرعة ليلى مزرعة عضوية للتعلم في نويبع، بنزرع خضر ونباتات طبية وعطرية، ونستقبل المتطوعين، وندعم المجتمع المحلي.",
        )
        self.assertContains(res_ar, "رؤيتنا")
        self.assertContains(res_ar, "رسالتنا")
        self.assertContains(res_ar, "الاستدامة والمحافظة على الموارد الطبيعية.")
        self.assertContains(res_ar, "Sustainability")
        self.assertContains(res_ar, "الزراعة المستدامة")
        self.assertContains(res_ar, "البحث والتطوير")
        for unwanted_ar in ("أولًا:", "ثانيًا", "ثالثًا", "رابعًا:", "خامسًا:"):
            self.assertNotContains(res_ar, unwanted_ar)

        xml_pub = self.client.get("/sitemap.xml", HTTP_HOST="localhost").content.decode("utf-8")
        self.assertIn("http://localhost/en/about/", xml_pub)
        self.assertIn("http://localhost/ar/about/", xml_pub)

        # Unfinished future routes must stay unavailable (404) & out of navbar
        for hidden_url in ("/en/honey/", "/en/experiences/", "/en/community/", "/en/hotels-and-camps/"):
            self.assertEqual(self.client.get(hidden_url, HTTP_HOST="localhost").status_code, 404)
            self.assertNotContains(res_en, hidden_url)

        # Unpublishing About hides it everywhere (404 + removed from nav, footer & sitemap)
        about = CmsPage.objects.get(slug="about")
        about.is_published = False
        about.save()

        self.assertEqual(self.client.get("/en/about/", HTTP_HOST="localhost").status_code, 404)
        self.assertEqual(self.client.get("/ar/about/", HTTP_HOST="localhost").status_code, 404)
        home_res = self.client.get("/en/", HTTP_HOST="localhost")
        self.assertNotContains(home_res, 'href="/en/about/"')
        xml_hidden = self.client.get("/sitemap.xml", HTTP_HOST="localhost").content.decode("utf-8")
        self.assertNotIn("/about/", xml_hidden)

    def test_video_image_validation_and_plain_text_xss_escaping(self):
        import io
        from PIL import Image
        from django.core.files.uploadedfile import SimpleUploadedFile
        from apps.core.models import CmsPage, PageSection

        about = CmsPage.objects.get(slug="about")
        sec = PageSection.objects.get(page=about, section_key="who-we-are")
        self.client.force_login(self.admin_cms)

        # Reject non-YouTube/Vimeo video URL & javascript XSS link & oversized/bad image
        bad_img = SimpleUploadedFile("bad.txt", b"not-an-image", content_type="text/plain")
        res_bad = self.client.post(
            f"/en/dashboard/cms/sections/{sec.pk}/edit/",
            {
                "section_key": sec.section_key,
                "layout_type": sec.layout_type,
                "heading_en": "Test",
                "heading_ar": "تجربة",
                "video_url": "https://evil.example.com/embed/123",
                "cta_url": "javascript:alert(1)",
                "image": bad_img,
                "display_order": 1,
                "is_published": "on",
            },
            HTTP_HOST="localhost",
        )
        self.assertEqual(res_bad.status_code, 200)
        self.assertFormError(res_bad.context["form"], "video_url", "Only YouTube or Vimeo video URLs are supported.")

        # Accept valid YouTube URL + valid PNG image + plain text containing <script> (must be auto-escaped!)
        buf = io.BytesIO()
        Image.new("RGB", (40, 40), (36, 91, 27)).save(buf, format="PNG")
        good_img = SimpleUploadedFile("farm.png", buf.getvalue(), content_type="image/png")

        res_ok = self.client.post(
            f"/en/dashboard/cms/sections/{sec.pk}/edit/",
            {
                "section_key": sec.section_key,
                "layout_type": sec.layout_type,
                "heading_en": "Story <script>alert(1)</script>",
                "heading_ar": "من نحن",
                "body_en": "Updated plain copy\n<img src=x onerror=alert(1)>",
                "body_ar": sec.body_ar,
                "video_url": "https://youtu.be/dQw4w9WgXcQ",
                "image": good_img,
                "display_order": 1,
                "is_published": "on",
            },
            HTTP_HOST="localhost",
        )
        self.assertEqual(res_ok.status_code, 302)
        sec.refresh_from_db()
        self.assertEqual(sec.video_embed_url, "https://www.youtube-nocookie.com/embed/dQw4w9WgXcQ?rel=0")

        res_about = self.client.get("/en/about/", HTTP_HOST="localhost")
        self.assertEqual(res_about.status_code, 200)
        self.assertContains(res_about, "https://www.youtube-nocookie.com/embed/dQw4w9WgXcQ?rel=0")
        self.assertNotContains(res_about, "<script>alert(1)</script>")
        self.assertContains(res_about, "&lt;script&gt;alert(1)&lt;/script&gt;")
        self.assertNotContains(res_about, "<img src=x onerror=alert(1)>")
        # Clean up uploaded test image file
        if sec.image:
            sec.image.delete(save=False)

    def test_seed_cms_media_idempotency_optimization_and_marked_placeholders(self):
        import io
        import tempfile
        from pathlib import Path
        from PIL import Image
        from django.core.files.uploadedfile import SimpleUploadedFile
        from django.core.management import call_command
        from django.test import override_settings
        from apps.core.models import CmsPage, PageSection, SectionItem

        with tempfile.TemporaryDirectory() as tmp_media, tempfile.TemporaryDirectory() as tmp_src:
            src_dir = Path(tmp_src)
            # Create approved + Mission + Activity test photos (keep 1 activity photo absent to verify placeholder flagging)
            for fname, size in (
                ("WhatsApp Image 2026-12-16 at 8.14.37 PM (1).jpeg", (2200, 1200)),
                ("WhatsApp Image 2026-12-25 at 4.00.00 AM (1).jpeg", (1500, 2000)),
                ("WhatsApp Image 2026-12-25 at 3.59.39 AM (3).jpeg", (1500, 2000)),
                ("WhatsApp Image 2026-12-25 at 3.59.46 AM (2).jpeg", (1500, 2000)),
                ("WhatsApp Image 2026-12-25 at 3.59.50 AM (2).jpeg", (1500, 2000)),
                ("WhatsApp Image 2026-12-16 at 8.14.37 PM (2).jpeg", (1300, 1800)),
                ("WhatsApp Image 2026-12-16 at 8.14.40 PM (1).jpeg", (1300, 2000)),
                ("WhatsApp Image 2026-12-25 at 3.59.39 AM.jpeg", (1320, 1003)),
                ("WhatsApp Image 2026-12-25 at 4.00.02 AM (1).jpeg", (1200, 1600)),
                ("WhatsApp Image 2026-12-25 at 3.59.58 AM (1).jpeg", (900, 1600)),
                ("WhatsApp Image 2026-12-16 at 8.14.37 PM.jpeg", (1200, 1600)),
            ):
                Image.new("RGB", size, (36, 91, 27)).save(src_dir / fname, format="JPEG")

            with override_settings(MEDIA_ROOT=tmp_media):
                # 1. Missing source directory skips cleanly with zero error
                call_command("seed_cms_media", source_dir=str(src_dir / "missing"))

                # 2. Initial run attaches optimized WebP photos (hero <=1600, sections/items <=1200)
                call_command("seed_cms_media", source_dir=str(src_dir))

                about = CmsPage.objects.get(slug="about")
                self.assertTrue(about.hero_image.name.endswith(".webp"))
                with Image.open(about.hero_image.path) as hero_im:
                    self.assertLessEqual(max(hero_im.size), 1600)
                    self.assertEqual(hero_im.format, "WEBP")

                sec_who = PageSection.objects.get(page=about, section_key="who-we-are")
                self.assertTrue(sec_who.image.name.endswith(".webp"))
                with Image.open(sec_who.image.path) as s_im:
                    self.assertLessEqual(max(s_im.size), 1200)

                sec_mission = PageSection.objects.get(page=about, section_key="our-mission")
                mission_items = list(sec_mission.items.filter(is_published=True).order_by("display_order"))
                self.assertEqual(len(mission_items), 3)
                for m_item in mission_items:
                    self.assertTrue(m_item.image.name.endswith(".webp"))
                    with Image.open(m_item.image.path) as m_im:
                        self.assertLessEqual(max(m_im.size), 1200)

                sec_act = PageSection.objects.get(page=about, section_key="farming-and-rd")
                herbs = SectionItem.objects.get(section=sec_act, title_en="Medicinal & Aromatic Plants")
                self.assertTrue(herbs.image.name.endswith(".webp"))
                self.assertFalse(herbs.has_placeholder)
                for attached_title in (
                    "Sustainable Agriculture",
                    "Superfoods & Specialty Crops",
                    "Beekeeping & Biodiversity",
                    "Research & Development",
                ):
                    act = SectionItem.objects.get(section=sec_act, title_en=attached_title)
                    self.assertTrue(act.image.name.endswith(".webp"), attached_title)
                    self.assertFalse(act.has_placeholder, attached_title)

                # Activity item missing its source file stays safely flagged as placeholder
                missing_act = SectionItem.objects.get(section=sec_act, title_en="Community Development")
                self.assertFalse(bool(missing_act.image))
                self.assertTrue(missing_act.has_placeholder)

                # Public About renders real photos, mobile image/text reverse classes, + marked [Placeholder] on missing item
                res_en = self.client.get("/en/about/", HTTP_HOST="localhost")
                self.assertContains(res_en, herbs.image.url)
                self.assertContains(res_en, "order-1 order-lg-2")
                self.assertContains(res_en, "order-2 order-lg-1")
                self.assertContains(res_en, "[Placeholder]")
                res_ar = self.client.get("/ar/about/", HTTP_HOST="localhost")
                self.assertContains(res_ar, "[محتوى مؤقت]")

                # 3. Dashboard replacement upload resizes & compresses to WebP, and seed NEVER overwrites it
                self.client.force_login(self.admin_cms)
                buf = io.BytesIO()
                Image.new("RGB", (2400, 1800), (230, 160, 27)).save(buf, format="PNG")
                custom_upload = SimpleUploadedFile("custom_farm.png", buf.getvalue(), content_type="image/png")
                res_up = self.client.post(
                    f"/en/dashboard/cms/items/{herbs.pk}/edit/",
                    {
                        "title_en": herbs.title_en,
                        "title_ar": herbs.title_ar,
                        "subtitle_en": herbs.subtitle_en,
                        "subtitle_ar": herbs.subtitle_ar,
                        "body_en": herbs.body_en,
                        "body_ar": herbs.body_ar,
                        "icon_class": herbs.icon_class,
                        "image": custom_upload,
                        "image_alt_en": "Custom dashboard herbs photo",
                        "image_alt_ar": "صورة أعشاب مرفوعة من لوحة التحكم",
                        "display_order": herbs.display_order,
                        "is_published": "on",
                    },
                    HTTP_HOST="localhost",
                )
                self.assertEqual(res_up.status_code, 302)
                herbs.refresh_from_db()
                custom_name = herbs.image.name
                self.assertIn("custom_farm", custom_name)
                self.assertTrue(custom_name.endswith(".webp"))
                with Image.open(herbs.image.path) as c_im:
                    self.assertLessEqual(max(c_im.size), 1200)

                # Re-running seed_cms_media MUST NOT overwrite the dashboard upload
                call_command("seed_cms_media", source_dir=str(src_dir))
                herbs.refresh_from_db()
                self.assertEqual(herbs.image.name, custom_name)
                self.assertEqual(herbs.image_alt_en, "Custom dashboard herbs photo")

    def test_home_volunteer_camp_section_renders_bilingually_and_is_hideable(self):
        # 1. Verify section order & EN content
        res_en = self.client.get("/en/", HTTP_HOST="localhost")
        self.assertEqual(res_en.status_code, 200)
        html_en = res_en.content.decode("utf-8")
        self.assertIn("Farm Camp for Volunteers", html_en)
        self.assertIn("Volunteer With Us", html_en)
        self.assertIn("Learn and grow with us on our farm", html_en)
        self.assertIn(
            "Stay on Layla Farm. Join our volunteer camp inside the farm in Nuweiba, learn organic growing, and be part of our community.",
            html_en,
        )
        self.assertIn("2 Hours", html_en)
        self.assertIn("1 Day", html_en)
        self.assertIn("1 Week", html_en)
        self.assertIn("[Placeholder]", html_en)
        self.assertIn("Book Now", html_en)
        self.assertIn("https://wa.me/201061015541?text=", html_en)

        # Position check: Section 1 Hero -> Section 2 #farm-emblem -> Section 3 #volunteer-camp -> #story
        pos_emblem = html_en.index('id="farm-emblem"')
        pos_camp = html_en.index('id="volunteer-camp"')
        pos_story = html_en.index('id="story"')
        self.assertLess(pos_emblem, pos_camp)
        self.assertLess(pos_camp, pos_story)

        # 2. Verify AR content keeps "Farm Camp for Volunteers" in English and uses Arabic copy
        res_ar = self.client.get("/ar/", HTTP_HOST="localhost")
        self.assertEqual(res_ar.status_code, 200)
        html_ar = res_ar.content.decode("utf-8")
        self.assertIn("Farm Camp for Volunteers", html_ar)
        self.assertIn("تطوّع معنا", html_ar)
        self.assertIn("تعلّم وانمُ معنا في مزرعتنا", html_ar)
        self.assertIn("ساعتان", html_ar)
        self.assertIn("يوم واحد", html_ar)
        self.assertIn("أسبوع واحد", html_ar)
        self.assertIn("[محتوى مؤقت]", html_ar)
        self.assertIn("احجز الآن", html_ar)
        self.assertIn("https://wa.me/201061015541?text=", html_ar)

        # 3. Verify no prices exist inside the volunteer camp section markup
        camp_slice = html_en[pos_camp:pos_story]
        self.assertNotIn("EGP", camp_slice)
        self.assertNotIn("ج.م", camp_slice)

        # 4. Verify home CmsPage does NOT leak into public navbar / sitemap / about nav
        self.assertNotIn('href="/en/home/"', html_en)

        # 5. Verify CMS manager can hide the section from the dashboard and restore it
        from apps.core.models import PageSection

        camp_sec = PageSection.objects.get(page__slug="home", section_key="farm-camp-volunteers")
        self.client.force_login(self.admin_cms)
        res_hide = self.client.post(
            f"/en/dashboard/cms/sections/{camp_sec.pk}/edit/",
            {
                "section_key": camp_sec.section_key,
                "layout_type": camp_sec.layout_type,
                "eyebrow_en": camp_sec.eyebrow_en,
                "eyebrow_ar": camp_sec.eyebrow_ar,
                "heading_en": camp_sec.heading_en,
                "heading_ar": camp_sec.heading_ar,
                "body_en": camp_sec.body_en,
                "body_ar": camp_sec.body_ar,
                "cta_label_en": camp_sec.cta_label_en,
                "cta_label_ar": camp_sec.cta_label_ar,
                "cta_url": camp_sec.cta_url,
                "display_order": camp_sec.display_order,
                "is_published": "",
            },
            HTTP_HOST="localhost",
        )
        self.assertEqual(res_hide.status_code, 302)
        res_hidden = self.client.get("/en/", HTTP_HOST="localhost")
        self.assertEqual(res_hidden.status_code, 200)
        self.assertNotIn('id="volunteer-camp"', res_hidden.content.decode("utf-8"))
        self.assertIn('id="farm-emblem"', res_hidden.content.decode("utf-8"))
        self.assertIn('id="story"', res_hidden.content.decode("utf-8"))
