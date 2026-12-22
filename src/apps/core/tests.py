from pathlib import Path

from django.conf import settings
from django.contrib.auth import get_user_model
from django.db import connection
from django.template import loader
from django.test import Client, RequestFactory, TestCase, override_settings
from django.test.utils import CaptureQueriesContext
from django.views.defaults import server_error

from apps.customers.services import register_customer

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
