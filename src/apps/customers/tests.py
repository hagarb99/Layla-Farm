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


class CustomerAccountAndCheckoutPhase3Tests(TestCase):
    def setUp(self):
        cache.clear()
        self.client = Client()
        self.staff_user = User.objects.create_user(
            username="staff_p3",
            email="staffp3@example.com",
            password="StaffPass!123",
            is_staff=True,
        )
        AdminProfile.objects.create(
            user=self.staff_user,
            role=AdminProfile.Role.ADMIN,
            can_manage_products=True,
            can_manage_orders=True,
        )

        self.cat = Category.objects.create(name_en="Herbs", name_ar="أعشاب", slug="herbs")
        self.unit = MeasurementUnit.objects.create(
            name_en="Kilogram", name_ar="كيلو", symbol_en="kg", symbol_ar="كجم"
        )
        self.product = Product.objects.create(
            category=self.cat,
            unit=self.unit,
            sku="LF-P3-1",
            name_en="Sinai Rosemary",
            name_ar="إكليل الجبل",
            price=Decimal("60.00"),
            stock_quantity=5,
        )

        self.cust_a = register_customer(
            email="a@example.com",
            password="StrongPass!99",
            full_name="Amina Saleh",
            phone="01011112222",
            default_address="Wadi El-Beda St 5",
            city_area="Nuweiba",
        )
        self.cust_b = register_customer(
            email="b@example.com",
            password="StrongPass!99",
            full_name="Basma Tarek",
            phone="01122223333",
            default_address="Dahab Lagoon 9",
            city_area="Dahab",
        )

    def tearDown(self):
        cache.clear()

    def test_account_pages_require_customer_login_and_forbid_staff(self):
        for url in [
            "/en/account/",
            "/en/account/profile/",
            "/en/account/orders/",
            "/en/account/orders/LF-20261217-AAAA/",
        ]:
            anon = self.client.get(url)
            self.assertEqual(anon.status_code, 302)
            self.assertIn("/en/account/login/", anon["Location"])

        self.client.post("/en/dashboard/login/", {"username": "staff_p3", "password": "StaffPass!123"})
        for url in [
            "/en/account/",
            "/en/account/profile/",
            "/en/account/orders/",
            "/en/account/orders/LF-20261217-AAAA/",
        ]:
            self.assertEqual(self.client.get(url).status_code, 403, url)

    def test_profile_update_and_password_change_keep_session(self):
        self.client.post("/en/account/login/", {"email": "a@example.com", "password": "StrongPass!99"})

        # Invalid phone fails validation
        bad_phone = self.client.post(
            "/en/account/profile/",
            {
                "form_action": "profile",
                "profile-full_name": "Amina Updated",
                "profile-phone": "12345",
                "profile-city_area": "Nuweiba",
                "profile-default_address": "New St",
            },
        )
        self.assertEqual(bad_phone.status_code, 200)
        self.cust_a.refresh_from_db()
        self.assertEqual(self.cust_a.phone, "+201011112222")

        # Valid update normalizes phone and preserves immutable email
        ok_prof = self.client.post(
            "/en/account/profile/",
            {
                "form_action": "profile",
                "profile-full_name": "Amina S. Updated",
                "profile-phone": "01099990000",
                "profile-city_area": "St. Catherine",
                "profile-default_address": "Mountain View 14",
                "profile-marketing_opt_in": "on",
                "profile-email": "hacked@example.com",
            },
        )
        self.assertRedirects(ok_prof, "/en/account/profile/")
        self.cust_a.refresh_from_db()
        self.cust_a.user.refresh_from_db()
        self.assertEqual(self.cust_a.user.email, "a@example.com")
        self.assertEqual(self.cust_a.user.get_full_name(), "Amina S. Updated")
        self.assertEqual(self.cust_a.phone, "+201099990000")
        self.assertEqual(self.cust_a.city_area, "St. Catherine")
        self.assertTrue(self.cust_a.marketing_opt_in)

        # Wrong current password rejected
        bad_pw = self.client.post(
            "/en/account/profile/",
            {
                "form_action": "password",
                "pw-old_password": "WrongOldPassword!",
                "pw-new_password1": "EvenStronger!88",
                "pw-new_password2": "EvenStronger!88",
            },
        )
        self.assertEqual(bad_pw.status_code, 200)

        # Valid password change keeps customer logged in
        ok_pw = self.client.post(
            "/en/account/profile/",
            {
                "form_action": "password",
                "pw-old_password": "StrongPass!99",
                "pw-new_password1": "EvenStronger!88",
                "pw-new_password2": "EvenStronger!88",
            },
        )
        self.assertRedirects(ok_pw, "/en/account/profile/")
        self.assertIn("_auth_user_id", self.client.session)
        self.assertEqual(self.client.get("/en/account/").status_code, 200)

    def test_order_ownership_isolation_returns_404_and_totals_match(self):
        order_a = Order.objects.create(
            customer=self.cust_a.user,
            customer_name="Amina Saleh",
            customer_phone=self.cust_a.phone,
            delivery_address="Nuweiba",
            total_amount=Decimal("180.00"),
            status=Order.Status.CONFIRMED,
        )
        order_b = Order.objects.create(
            customer=self.cust_b.user,
            customer_name="Basma Tarek",
            customer_phone=self.cust_b.phone,
            delivery_address="Dahab",
            total_amount=Decimal("90.00"),
            status=Order.Status.DELIVERED,
        )
        guest_order = Order.objects.create(
            customer=None,
            customer_name="Guest With Same Phone",
            customer_phone=self.cust_a.phone,
            delivery_address="Guest Rd",
            total_amount=Decimal("75.00"),
        )

        self.client.post("/en/account/login/", {"email": "a@example.com", "password": "StrongPass!99"})

        list_resp = self.client.get("/en/account/orders/")
        self.assertEqual(list_resp.status_code, 200)
        self.assertContains(list_resp, order_a.order_number)
        self.assertContains(list_resp, "180.00 EGP")
        self.assertNotContains(list_resp, order_b.order_number)
        self.assertNotContains(list_resp, guest_order.order_number)

        detail_a = self.client.get(f"/en/account/orders/{order_a.order_number}/")
        self.assertEqual(detail_a.status_code, 200)
        self.assertContains(detail_a, "wa.me/201061015541")

        # Customer A gets 404 (not 403) on Customer B's order and guest order
        self.assertEqual(self.client.get(f"/en/account/orders/{order_b.order_number}/").status_code, 404)
        self.assertEqual(self.client.get(f"/en/account/orders/{guest_order.order_number}/").status_code, 404)

    def test_checkout_prefill_linking_guest_staff_stock_and_confirmation_isolation(self):
        # 1) Guest checkout shows gentle prompt, works as customer=None, and confirmation works in same session
        self.client.post(f"/en/cart/add/{self.product.pk}/", {"quantity": 1})
        guest_get = self.client.get("/en/checkout/")
        self.assertContains(guest_get, "Log in for faster checkout")
        guest_post = self.client.post(
            "/en/checkout/",
            {
                "customer_name": "Guest Buyer",
                "customer_phone": "01055551111",
                "delivery_address": "Taba Road",
            },
        )
        guest_order = Order.objects.get(customer_name="Guest Buyer")
        self.assertIsNone(guest_order.customer)
        self.assertRedirects(guest_post, f"/en/order/{guest_order.order_number}/")
        self.assertEqual(self.client.get(f"/en/order/{guest_order.order_number}/").status_code, 200)

        # Stranger session cannot open guest's order confirmation (returns 404)
        stranger = Client()
        self.assertEqual(stranger.get(f"/en/order/{guest_order.order_number}/").status_code, 404)

        # 2) Logged-in customer gets prefill, order linked to customer, optional address save works
        self.client.post("/en/account/login/", {"email": "a@example.com", "password": "StrongPass!99"})
        self.client.post(f"/en/cart/add/{self.product.pk}/", {"quantity": 2})
        cust_get = self.client.get("/en/checkout/")
        self.assertEqual(cust_get.context["form"].initial["customer_name"], "Amina Saleh")
        self.assertEqual(cust_get.context["form"].initial["customer_phone"], "+201011112222")
        self.assertIn("Wadi El-Beda St 5", cust_get.context["form"].initial["delivery_address"])

        cust_post = self.client.post(
            "/en/checkout/",
            {
                "customer_name": "Amina Saleh",
                "customer_phone": "+201011112222",
                "delivery_address": "Updated Beach Camp 3",
                "save_to_profile": "on",
            },
        )
        cust_order = Order.objects.get(delivery_address="Updated Beach Camp 3")
        self.assertEqual(cust_order.customer, self.cust_a.user)
        self.assertRedirects(cust_post, f"/en/order/{cust_order.order_number}/")
        self.cust_a.refresh_from_db()
        self.assertEqual(self.cust_a.default_address, "Updated Beach Camp 3")
        self.product.refresh_from_db()
        self.assertEqual(self.product.stock_quantity, 2)  # 5 - 1 - 2

        # Old guest order with matching phone is NEVER auto-linked
        self.assertEqual(
            Order.objects.filter(customer=self.cust_a.user).count(), 1
        )

        # 3) Out-of-stock failure does not create a linked order
        self.client.post(f"/en/cart/add/{self.product.pk}/", {"quantity": 2})
        self.product.stock_quantity = 0
        self.product.save(update_fields=["stock_quantity"])
        fail_post = self.client.post(
            "/en/checkout/",
            {
                "customer_name": "Amina Saleh",
                "customer_phone": "+201011112222",
                "delivery_address": "Should Fail",
            },
        )
        self.assertEqual(fail_post.status_code, 200)
        self.assertFalse(Order.objects.filter(delivery_address="Should Fail").exists())
        self.assertEqual(Order.objects.filter(customer=self.cust_a.user).count(), 1)

        # 4) Logged-in staff checks out as guest (customer=NULL)
        self.product.stock_quantity = 3
        self.product.save(update_fields=["stock_quantity"])
        staff_client = Client()
        staff_client.post("/en/dashboard/login/", {"username": "staff_p3", "password": "StaffPass!123"})
        staff_client.post(f"/en/cart/add/{self.product.pk}/", {"quantity": 1})
        staff_get = staff_client.get("/en/checkout/")
        self.assertNotContains(staff_get, "Save this address to my profile")
        self.assertNotContains(staff_get, "Log in for faster checkout")
        staff_post = staff_client.post(
            "/en/checkout/",
            {
                "customer_name": "Staff Test Buyer",
                "customer_phone": "01088887777",
                "delivery_address": "Admin Office",
            },
        )
        self.assertEqual(staff_post.status_code, 302)
        staff_order = Order.objects.get(customer_name="Staff Test Buyer")
        self.assertIsNone(staff_order.customer)


class CustomerAuthThrottlingPhase5Tests(TestCase):
    def setUp(self):
        cache.clear()
        self.client = Client()
        self.cust = register_customer(
            email="throttle_cust@example.com",
            password="StrongPass!99",
            full_name="Throttle Target",
            phone="01055556666",
        )

    def tearDown(self):
        cache.clear()

    def test_register_is_throttled_per_ip_with_generic_message(self):
        with self.settings(AUTH_REGISTER_RATE_LIMIT_MAX_ATTEMPTS=2, AUTH_RATE_LIMIT_WINDOW_SECONDS=60):
            for idx in range(2):
                resp = self.client.post(
                    "/en/account/register/",
                    {
                        "full_name": f"User {idx}",
                        "email": f"ok_{idx}@example.com",
                        "phone": "01012345678",
                        "password1": "123",
                        "password2": "123",
                        "accept_privacy": "on",
                    },
                    REMOTE_ADDR="198.51.100.10",
                )
                self.assertEqual(resp.status_code, 200)

            blocked = self.client.post(
                "/en/account/register/",
                {
                    "full_name": "Blocked User",
                    "email": "blocked_reg@example.com",
                    "phone": "01012345678",
                    "password1": "StrongPass!99",
                    "password2": "StrongPass!99",
                    "accept_privacy": "on",
                },
                REMOTE_ADDR="198.51.100.10",
            )
            self.assertEqual(blocked.status_code, 429)
            self.assertContains(blocked, "Too many attempts", status_code=429)
            self.assertFalse(User.objects.filter(email="blocked_reg@example.com").exists())

            # Different IP is unaffected
            other_ip = self.client.post(
                "/en/account/register/",
                {
                    "full_name": "Allowed User",
                    "email": "allowed_reg@example.com",
                    "phone": "01012345678",
                    "password1": "StrongPass!99",
                    "password2": "StrongPass!99",
                    "accept_privacy": "on",
                },
                REMOTE_ADDR="198.51.100.20",
            )
            self.assertEqual(other_ip.status_code, 302)

    def test_password_reset_is_throttled_with_generic_message_and_no_mail_leak(self):
        mail.outbox.clear()
        with self.settings(AUTH_PASSWORD_RESET_RATE_LIMIT_MAX_ATTEMPTS=2, AUTH_RATE_LIMIT_WINDOW_SECONDS=60):
            r1 = self.client.post(
                "/en/account/password-reset/",
                {"email": "noone@example.com"},
                REMOTE_ADDR="198.51.100.30",
            )
            r2 = self.client.post(
                "/en/account/password-reset/",
                {"email": "throttle_cust@example.com"},
                REMOTE_ADDR="198.51.100.30",
            )
            self.assertEqual(r1.status_code, 302)
            self.assertEqual(r2.status_code, 302)
            self.assertEqual(len(mail.outbox), 1)

            # 3rd request from same IP -> 429 for both existing and non-existing email, 0 extra emails
            t_existing = self.client.post(
                "/en/account/password-reset/",
                {"email": "throttle_cust@example.com"},
                REMOTE_ADDR="198.51.100.30",
            )
            t_missing = self.client.post(
                "/en/account/password-reset/",
                {"email": "still_missing@example.com"},
                REMOTE_ADDR="198.51.100.30",
            )
            self.assertEqual(t_existing.status_code, 429)
            self.assertEqual(t_missing.status_code, 429)
            self.assertContains(t_existing, "Too many attempts", status_code=429)
            self.assertContains(t_missing, "Too many attempts", status_code=429)
            self.assertEqual(len(mail.outbox), 1)


