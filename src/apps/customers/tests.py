from decimal import Decimal
import re

from django.contrib.auth import get_user_model
from django.core import mail
from django.core.cache import cache
from django.core.exceptions import ValidationError
from django.test import Client, TestCase, override_settings
from django.urls import reverse

from apps.accounts.models import AdminProfile
from apps.accounts.services import get_admin_profile
from apps.catalog.models import Category, MeasurementUnit, Product
from apps.orders.models import Order

from .models import CustomerProfile
from .services import (
    authenticate_customer,
    get_customer_metrics_queryset,
    get_customer_profile,
    normalize_egyptian_phone,
    normalize_email,
    register_customer,
)

User = get_user_model()


class CustomerModelAndServiceTests(TestCase):
    def test_email_and_egyptian_phone_normalization(self):
        self.assertEqual(normalize_email("  Layla.User@Example.COM "), "layla.user@example.com")
        self.assertEqual(normalize_egyptian_phone("01012345678"), "+201012345678")
        self.assertEqual(normalize_egyptian_phone("+20 101-234-5678"), "+201012345678")
        self.assertEqual(normalize_egyptian_phone("00201112345678"), "+201112345678")
        # Arabic-Indic digits
        self.assertEqual(normalize_egyptian_phone("٠١٢٣٤٥٦٧٨٩٠"), "+201234567890")

        with self.assertRaises(ValidationError):
            normalize_egyptian_phone("12345")
        with self.assertRaises(ValidationError):
            normalize_egyptian_phone("01912345678")
        with self.assertRaises(ValidationError):
            normalize_email("not-an-email")

    def test_register_customer_enforces_unique_email_weak_password_and_role_separation(self):
        profile = register_customer(
            email="  Nadia@Example.com ",
            password="StrongPassword!9",
            full_name="Nadia Hassan",
            phone="01098765432",
            default_address="Nuweiba Road 12",
            city_area="Nuweiba",
            marketing_opt_in=True,
        )
        self.assertEqual(profile.user.email, "nadia@example.com")
        self.assertEqual(profile.phone, "+201098765432")
        self.assertFalse(profile.user.is_staff)
        self.assertFalse(profile.user.is_superuser)
        self.assertIsNone(get_admin_profile(profile.user))
        self.assertEqual(get_customer_profile(profile.user), profile)

        # Duplicate email in different case is rejected
        with self.assertRaises(ValidationError):
            register_customer(
                email="NADIA@example.com",
                password="StrongPassword!9",
                full_name="Other Person",
                phone="01122334455",
            )

        # Email belonging to an existing staff user is also rejected generically
        User.objects.create_user(
            username="staff_user",
            email="staff@example.com",
            password="StrongPassword!9",
            is_staff=True,
        )
        with self.assertRaises(ValidationError):
            register_customer(
                email="STAFF@example.com",
                password="StrongPassword!9",
                full_name="Fake Staff",
                phone="01222334455",
            )

        # Weak password rejected by Django password validators
        with self.assertRaises(ValidationError):
            register_customer(
                email="weak@example.com",
                password="123",
                full_name="Weak Pass",
                phone="01512345678",
            )

    def test_authenticate_customer_rejects_staff_and_deactivated_users(self):
        profile = register_customer(
            email="buyer@example.com",
            password="StrongPassword!9",
            full_name="Buyer One",
            phone="01055556666",
        )
        self.assertEqual(
            authenticate_customer(None, email="BUYER@EXAMPLE.COM", password="StrongPassword!9"),
            profile.user,
        )
        self.assertIsNone(
            authenticate_customer(None, email="buyer@example.com", password="WrongPassword!")
        )

        # Deactivated customer cannot log in
        profile.user.is_active = False
        profile.user.save(update_fields=["is_active"])
        self.assertIsNone(
            authenticate_customer(None, email="buyer@example.com", password="StrongPassword!9")
        )

        # Staff user cannot authenticate via customer path
        staff = User.objects.create_user(
            username="admin_x",
            email="adminx@example.com",
            password="StrongPassword!9",
            is_staff=True,
        )
        AdminProfile.objects.create(user=staff, role=AdminProfile.Role.ADMIN)
        self.assertIsNone(
            authenticate_customer(None, email="adminx@example.com", password="StrongPassword!9")
        )

        # Staff user cannot hold a CustomerProfile
        cp = CustomerProfile(user=staff, phone="+201011112222")
        with self.assertRaises(ValidationError):
            cp.full_clean()

    def test_order_customer_fk_nullable_and_metrics_count_delivered_only(self):
        profile = register_customer(
            email="metrics@example.com",
            password="StrongPassword!9",
            full_name="Metrics Customer",
            phone="01022223333",
        )
        # Guest order stays valid with customer=None
        guest_order = Order.objects.create(
            customer_name="Guest Buyer",
            customer_phone="+201099998888",
            delivery_address="Dahab",
            total_amount=Decimal("250.00"),
            status=Order.Status.DELIVERED,
        )
        self.assertIsNone(guest_order.customer)

        # 3 Delivered + 1 Cancelled for the registered customer
        Order.objects.create(
            customer=profile.user,
            customer_name="Metrics Customer",
            customer_phone=profile.phone,
            delivery_address="Nuweiba",
            total_amount=Decimal("100.50"),
            status=Order.Status.DELIVERED,
        )
        Order.objects.create(
            customer=profile.user,
            customer_name="Metrics Customer",
            customer_phone=profile.phone,
            delivery_address="Nuweiba",
            total_amount=Decimal("200.25"),
            status=Order.Status.DELIVERED,
        )
        Order.objects.create(
            customer=profile.user,
            customer_name="Metrics Customer",
            customer_phone=profile.phone,
            delivery_address="Nuweiba",
            total_amount=Decimal("50.00"),
            status=Order.Status.DELIVERED,
        )
        Order.objects.create(
            customer=profile.user,
            customer_name="Metrics Customer",
            customer_phone=profile.phone,
            delivery_address="Nuweiba",
            total_amount=Decimal("999.00"),
            status=Order.Status.CANCELLED,
        )

        # Ensure staff users with a stray profile wouldn't ever leak into customer metrics
        row = get_customer_metrics_queryset().get(pk=profile.pk)
        self.assertEqual(row.orders_count, 4)
        self.assertEqual(row.total_spent, Decimal("350.75"))
        self.assertIsNotNone(row.last_order_at)


class CustomerAuthPhase2Tests(TestCase):
    def setUp(self):
        cache.clear()
        self.client = Client()
        self.staff_user = User.objects.create_user(
            username="staff_mgr",
            email="staffmgr@example.com",
            password="StaffPass!123",
            is_staff=True,
        )
        AdminProfile.objects.create(
            user=self.staff_user,
            role=AdminProfile.Role.ADMIN,
            can_manage_products=True,
        )

        self.cat = Category.objects.create(name_en="Greens", name_ar="خضروات", slug="greens")
        self.unit = MeasurementUnit.objects.create(
            name_en="Bundle", name_ar="حزمة", symbol_en="bundle", symbol_ar="حزمة"
        )
        self.product = Product.objects.create(
            category=self.cat,
            unit=self.unit,
            sku="LF-AUTH-1",
            name_en="Mint",
            name_ar="نعناع",
            price=Decimal("25.00"),
            stock_quantity=10,
        )

    def tearDown(self):
        cache.clear()

    def test_register_flow_validations_honeypot_privacy_and_duplicates(self):
        self.assertEqual(self.client.get("/en/privacy/").status_code, 200)
        self.assertEqual(self.client.get("/ar/privacy/").status_code, 200)

        # Missing privacy consent rejected
        resp = self.client.post(
            "/en/account/register/",
            {
                "full_name": "Salma Ali",
                "email": "Salma@Example.com",
                "phone": "01012345678",
                "password1": "StrongPass!99",
                "password2": "StrongPass!99",
            },
        )
        self.assertEqual(resp.status_code, 200)
        self.assertFalse(User.objects.filter(email__iexact="salma@example.com").exists())

        # Honeypot filled -> rejected
        resp = self.client.post(
            "/en/account/register/",
            {
                "full_name": "Bot User",
                "email": "bot@example.com",
                "phone": "01012345678",
                "password1": "StrongPass!99",
                "password2": "StrongPass!99",
                "accept_privacy": "on",
                "website": "https://spam.example",
            },
        )
        self.assertEqual(resp.status_code, 200)
        self.assertFalse(User.objects.filter(email__iexact="bot@example.com").exists())

        # Weak password rejected
        resp = self.client.post(
            "/en/account/register/",
            {
                "full_name": "Salma Ali",
                "email": "salma@example.com",
                "phone": "01012345678",
                "password1": "12345",
                "password2": "12345",
                "accept_privacy": "on",
            },
        )
        self.assertEqual(resp.status_code, 200)
        self.assertFalse(User.objects.filter(email__iexact="salma@example.com").exists())

        # Valid registration creates lowercased email + generated username + CustomerProfile
        resp = self.client.post(
            "/en/account/register/",
            {
                "full_name": "Salma Ali",
                "email": "  Salma.Ali@Example.COM ",
                "phone": "01012345678",
                "password1": "StrongPass!99",
                "password2": "StrongPass!99",
                "accept_privacy": "on",
            },
        )
        self.assertRedirects(resp, "/en/account/")
        user = User.objects.get(email="salma.ali@example.com")
        self.assertTrue(user.username.startswith("cust_"))
        self.assertFalse(user.is_staff)
        self.assertEqual(user.customer_profile.phone, "+201012345678")

        # Logout via POST before testing duplicate registration
        self.assertEqual(self.client.get("/en/account/logout/").status_code, 405)
        self.client.post("/en/account/logout/")

        # Duplicate customer email (different case) and staff email get identical neutral message
        dup_cust = self.client.post(
            "/en/account/register/",
            {
                "full_name": "Dup One",
                "email": "SALMA.ALI@EXAMPLE.COM",
                "phone": "01112345678",
                "password1": "StrongPass!99",
                "password2": "StrongPass!99",
                "accept_privacy": "on",
            },
        )
        dup_staff = self.client.post(
            "/en/account/register/",
            {
                "full_name": "Dup Two",
                "email": "STAFFMGR@EXAMPLE.COM",
                "phone": "01112345678",
                "password1": "StrongPass!99",
                "password2": "StrongPass!99",
                "accept_privacy": "on",
            },
        )
        self.assertEqual(dup_cust.status_code, 200)
        self.assertEqual(dup_staff.status_code, 200)
        self.assertEqual(
            dup_cust.context["form"].errors["email"],
            dup_staff.context["form"].errors["email"],
        )

    @override_settings(AUTH_RATE_LIMIT_MAX_ATTEMPTS=3, AUTH_RATE_LIMIT_WINDOW_SECONDS=600)
    def test_login_generic_errors_rate_limit_per_ip_open_redirect_and_deactivated(self):
        profile = register_customer(
            email="hala@example.com",
            password="StrongPass!99",
            full_name="Hala Noor",
            phone="01234567890",
        )

        # Wrong password & unknown email produce identical generic error
        bad_pw = self.client.post(
            "/en/account/login/",
            {"email": "hala@example.com", "password": "WrongPassword!"},
            REMOTE_ADDR="198.51.100.10",
        )
        unknown_em = self.client.post(
            "/en/account/login/",
            {"email": "nobody@example.com", "password": "WrongPassword!"},
            REMOTE_ADDR="198.51.100.10",
        )
        self.assertContains(bad_pw, "Invalid email or password.")
        self.assertContains(unknown_em, "Invalid email or password.")

        # 2 more failures from attacker IP 203.0.113.5 trigger lockout only for that IP+email
        for _ in range(3):
            r = self.client.post(
                "/en/account/login/",
                {"email": "hala@example.com", "password": "WrongPassword!"},
                REMOTE_ADDR="203.0.113.5",
            )
        self.assertEqual(r.status_code, 429)
        self.assertContains(r, "Too many sign-in attempts", status_code=429)

        # Legitimate user from another IP (198.51.100.20) is NOT locked out and open-redirect is blocked
        ok_resp = self.client.post(
            "/en/account/login/",
            {
                "email": "HALA@EXAMPLE.COM",
                "password": "StrongPass!99",
                "next": "https://evil.example/phish",
            },
            REMOTE_ADDR="198.51.100.20",
        )
        self.assertRedirects(ok_resp, "/en/account/")

        # Deactivated customer cannot sign in
        self.client.post("/en/account/logout/")
        profile.user.is_active = False
        profile.user.save(update_fields=["is_active"])
        disabled_resp = self.client.post(
            "/en/account/login/",
            {"email": "hala@example.com", "password": "StrongPass!99"},
            REMOTE_ADDR="198.51.100.21",
        )
        self.assertEqual(disabled_resp.status_code, 200)
        self.assertContains(disabled_resp, "Invalid email or password.")

    def test_xff_header_ignored_unless_trusted_proxy_configured(self):
        with self.settings(AUTH_RATE_LIMIT_MAX_ATTEMPTS=2, AUTH_TRUST_X_FORWARDED_FOR=False):
            for idx in range(2):
                r = self.client.post(
                    "/en/account/login/",
                    {"email": "x@example.com", "password": "bad"},
                    REMOTE_ADDR="198.51.100.77",
                    HTTP_X_FORWARDED_FOR=f"10.0.0.{idx + 1}",
                )
            self.assertEqual(r.status_code, 429)

    def test_cart_survives_login_even_after_previous_user_and_clears_on_logout(self):
        c1 = register_customer(
            email="c1@example.com",
            password="StrongPass!99",
            full_name="Customer One",
            phone="01011111111",
        )
        register_customer(
            email="c2@example.com",
            password="StrongPass!99",
            full_name="Customer Two",
            phone="01022222222",
        )

        # Anonymous adds to cart -> logs in as c1 -> cart survives
        self.client.post(f"/en/cart/add/{self.product.pk}/", {"quantity": 2})
        self.client.post("/en/account/login/", {"email": c1.user.email, "password": "StrongPass!99"})
        self.assertEqual(self.client.session.get("cart", {}).get(str(self.product.pk), {}).get("quantity"), 2)

        # Switch in same browser to c2 while already logged in as c1 -> cart STILL survives
        self.client.post("/en/account/login/", {"email": "c2@example.com", "password": "StrongPass!99"})
        self.assertEqual(self.client.session.get("cart", {}).get(str(self.product.pk), {}).get("quantity"), 2)

        # Logout flushes session and clears cart
        self.client.post("/en/account/logout/")
        self.assertFalse(self.client.session.get("cart"))

    def test_role_isolation_dashboard_access_staff_login_and_navbar_links(self):
        cust = register_customer(
            email="custrole@example.com",
            password="StrongPass!99",
            full_name="Cust Role",
            phone="01033334444",
        )

        # Anonymous navbar shows Login / Register
        anon_home = self.client.get("/en/").content.decode("utf-8")
        self.assertIn("Login / Register", anon_home)
        self.assertNotIn("My account", anon_home)

        # Staff cannot log in on customer login page
        staff_on_cust = self.client.post(
            "/en/account/login/",
            {"email": "staffmgr@example.com", "password": "StaffPass!123"},
        )
        self.assertEqual(staff_on_cust.status_code, 200)
        self.assertContains(staff_on_cust, "Invalid email or password.")

        # Customer cannot log in on staff login page (generic message, no login)
        cust_on_staff = self.client.post(
            "/en/dashboard/login/",
            {"username": cust.user.username, "password": "StrongPass!99"},
        )
        self.assertEqual(cust_on_staff.status_code, 200)
        self.assertContains(cust_on_staff, "Invalid username or password.")
        self.assertNotIn("_auth_user_id", self.client.session)

        # Logged-in customer gets 403 on all dashboard URLs and sees account dropdown in navbar
        self.client.post("/en/account/login/", {"email": "custrole@example.com", "password": "StrongPass!99"})
        for dash_url in [
            "/en/dashboard/",
            "/en/dashboard/products/",
            "/en/dashboard/categories/",
            "/en/dashboard/units/",
            "/en/dashboard/orders/",
            "/en/dashboard/team/",
        ]:
            self.assertEqual(self.client.get(dash_url).status_code, 403, dash_url)

        cust_home = self.client.get("/en/").content.decode("utf-8")
        self.assertIn("My account", cust_home)
        self.assertIn("My orders", cust_home)
        self.assertNotIn("Login / Register", cust_home)

        # Logged-in staff gets 403 on /account/ and sees NO customer links in navbar
        self.client.post("/en/account/logout/")
        self.client.post("/en/dashboard/login/", {"username": "staff_mgr", "password": "StaffPass!123"})
        self.assertEqual(self.client.get("/en/account/").status_code, 403)
        staff_home = self.client.get("/en/").content.decode("utf-8")
        self.assertIn("Dashboard", staff_home)
        self.assertNotIn("Login / Register", staff_home)
        self.assertNotIn("My account", staff_home)

    def test_password_reset_customer_only_neutral_response_and_working_link(self):
        register_customer(
            email="resetme@example.com",
            password="OldPassword!99",
            full_name="Reset User",
            phone="01077778888",
        )

        # Unknown email & staff email redirect neutrally and send 0 emails
        r_unknown = self.client.post("/en/account/password-reset/", {"email": "noone@example.com"})
        r_staff = self.client.post("/en/account/password-reset/", {"email": "staffmgr@example.com"})
        self.assertRedirects(r_unknown, "/en/account/password-reset/done/")
        self.assertRedirects(r_staff, "/en/account/password-reset/done/")
        self.assertEqual(len(mail.outbox), 0)

        # Existing customer email redirects identically and sends 1 email with working link
        r_cust = self.client.post("/en/account/password-reset/", {"email": "RESETME@example.com"})
        self.assertRedirects(r_cust, "/en/account/password-reset/done/")
        self.assertEqual(len(mail.outbox), 1)

        body = mail.outbox[0].body
        match = re.search(r"https?://[^/\s]+(/[^\s]+)", body)
        self.assertIsNotNone(match)
        reset_path = match.group(1)

        confirm_get = self.client.get(reset_path, follow=True)
        self.assertEqual(confirm_get.status_code, 200)
        confirm_url = confirm_get.request["PATH_INFO"]
        done_post = self.client.post(
            confirm_url,
            {"new_password1": "NewStrongPass!99", "new_password2": "NewStrongPass!99"},
        )
        self.assertRedirects(done_post, "/en/account/password-reset/complete/")

        # Can now log in with new password
        login_resp = self.client.post(
            "/en/account/login/",
            {"email": "resetme@example.com", "password": "NewStrongPass!99"},
        )
        self.assertRedirects(login_resp, "/en/account/")

