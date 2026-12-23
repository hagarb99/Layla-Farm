from decimal import Decimal

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from apps.accounts.models import AdminProfile
from apps.accounts.services import create_team_member, get_admin_profile
from apps.catalog.models import Category, MeasurementUnit, Product
from apps.orders.models import Order, OrderItem


class DashboardAccessAndCrudTests(TestCase):
    def setUp(self):
        User = get_user_model()
        self.super_user = User.objects.create_superuser(
            username="super_staff", email="super@example.com", password="StrongPass!123"
        )
        self.super_profile = get_admin_profile(self.super_user)
        self.regular_user = User.objects.create_user(
            username="customer", password="StrongPass!123", is_staff=False
        )
        self.category = Category.objects.create(name_en="Herbs", name_ar="أعشاب")
        self.unit = MeasurementUnit.objects.create(
            name_en="Bunch", name_ar="حزمة", symbol_en="bunch", symbol_ar="حزمة"
        )

    def test_dashboard_requires_staff_user(self):
        res_anon = self.client.get(reverse("dashboard:overview"), HTTP_HOST="localhost")
        self.assertEqual(res_anon.status_code, 302)

        self.client.force_login(self.regular_user)
        res_non_staff = self.client.get(reverse("dashboard:overview"), HTTP_HOST="localhost")
        self.assertEqual(res_non_staff.status_code, 403)

    def test_super_admin_can_create_product_and_cancel_order_restoring_stock(self):
        self.client.force_login(self.super_user)

        res_create = self.client.post(
            reverse("dashboard:product_create"),
            {
                "category": self.category.pk,
                "unit": self.unit.pk,
                "sku": "LF-01",
                "name_en": "Desert Mint",
                "name_ar": "نعناع سيناء",
                "description_en": "Fresh mint",
                "description_ar": "نعناع طازج",
                "price": "30.00",
                "stock_quantity": 10,
                "is_active": "on",
            },
            HTTP_HOST="localhost",
        )
        self.assertEqual(res_create.status_code, 302)
        product = Product.objects.get(name_en="Desert Mint")

        product.stock_quantity = 7
        product.save()
        order = Order.objects.create(
            customer_name="Salma",
            customer_phone="01061015541",
            delivery_address="Nuweiba",
            total_amount=Decimal("90.00"),
            stock_deducted=True,
        )
        OrderItem.objects.create(
            order=order,
            product=product,
            product_name_en=product.name_en,
            product_name_ar=product.name_ar,
            unit_label_en=self.unit.symbol_en,
            unit_label_ar=self.unit.symbol_ar,
            unit_price=Decimal("30.00"),
            quantity=3,
            line_total=Decimal("90.00"),
        )

        res_cancel = self.client.post(
            reverse("dashboard:order_detail", args=[order.pk]),
            {"status": Order.Status.CANCELLED, "admin_notes": "Customer requested cancel"},
            HTTP_HOST="localhost",
        )
        self.assertEqual(res_cancel.status_code, 302)
        product.refresh_from_db()
        order.refresh_from_db()
        self.assertEqual(product.stock_quantity, 10)
        self.assertFalse(order.stock_deducted)

    def test_dashboard_lists_render_bootstrap_delete_modal_without_native_confirm(self):
        Product.objects.create(
            category=self.category,
            unit=self.unit,
            name_en="Parsley",
            name_ar="بقدونس",
            price=Decimal("15.00"),
            stock_quantity=5,
        )
        self.client.force_login(self.super_user)
        for path in [
            "/en/dashboard/products/",
            "/ar/dashboard/products/",
            "/en/dashboard/categories/",
            "/en/dashboard/units/",
        ]:
            res = self.client.get(path, HTTP_HOST="localhost")
            self.assertEqual(res.status_code, 200)
            self.assertContains(res, "lfDeleteConfirmModal")
            self.assertNotContains(res, "return confirm(")

    def test_three_tier_rbac_enforcement_on_dashboard_views(self):
        admin_profile = create_team_member(
            actor_profile=self.super_profile,
            username="admin_products_only",
            email="",
            first_name="",
            last_name="",
            password="StrongPass!123",
            role=AdminProfile.Role.ADMIN,
            permissions={"can_manage_products": True},
        )
        assistant_profile = create_team_member(
            actor_profile=admin_profile,
            username="assistant_orders_only",
            email="",
            first_name="",
            last_name="",
            password="StrongPass!123",
            role=AdminProfile.Role.ASSISTANT,
            permissions={},  # created with 0 by admin; super admin grants orders below
        )
        assistant_profile.can_manage_orders = True
        assistant_profile.save()

        # Admin: allowed in products & team_list, blocked from orders & editing super_profile
        self.client.force_login(admin_profile.user)
        self.assertEqual(self.client.get(reverse("dashboard:product_list"), HTTP_HOST="localhost").status_code, 200)
        self.assertEqual(self.client.get(reverse("dashboard:order_list"), HTTP_HOST="localhost").status_code, 403)
        res_team = self.client.get(reverse("dashboard:team_list"), HTTP_HOST="localhost")
        self.assertEqual(res_team.status_code, 200)
        self.assertContains(res_team, "assistant_orders_only")
        self.assertNotContains(res_team, "super_staff")
        self.assertEqual(
            self.client.get(reverse("dashboard:team_edit", args=[self.super_profile.pk]), HTTP_HOST="localhost").status_code,
            403,
        )

        # Assistant: allowed in orders, blocked from products & zero access to team management
        self.client.force_login(assistant_profile.user)
        self.assertEqual(self.client.get(reverse("dashboard:order_list"), HTTP_HOST="localhost").status_code, 200)
        self.assertEqual(self.client.get(reverse("dashboard:product_list"), HTTP_HOST="localhost").status_code, 403)
        self.assertEqual(self.client.get(reverse("dashboard:team_list"), HTTP_HOST="localhost").status_code, 403)
        self.assertEqual(self.client.get(reverse("dashboard:team_create"), HTTP_HOST="localhost").status_code, 403)

    def test_dashboard_lists_paginate_and_preserve_filters(self):
        for idx in range(14):
            Product.objects.create(
                category=self.category,
                unit=self.unit,
                name_en=f"Crop {idx}",
                name_ar=f"محصول {idx}",
                price=Decimal("20.00"),
                stock_quantity=4,
                is_active=True,
            )
        for idx in range(17):
            Order.objects.create(
                customer_name=f"Buyer {idx}",
                customer_phone="01061015541",
                delivery_address="Nuweiba",
                total_amount=Decimal("50.00"),
                status=Order.Status.PENDING,
            )
        for idx in range(16):
            create_team_member(
                actor_profile=self.super_profile,
                username=f"helper_{idx}",
                email="",
                first_name="",
                last_name="",
                password="StrongPass!123",
                role=AdminProfile.Role.ASSISTANT,
                permissions={"can_manage_products": True},
            )

        self.client.force_login(self.super_user)

        res_prod = self.client.get("/en/dashboard/products/?status=in_stock&page=2", HTTP_HOST="localhost")
        self.assertEqual(res_prod.status_code, 200)
        self.assertEqual(res_prod.context["page_obj"].number, 2)
        self.assertContains(res_prod, "status=in_stock")
        self.assertContains(res_prod, "page=1")

        res_orders = self.client.get("/en/dashboard/orders/?status=pending&page=2", HTTP_HOST="localhost")
        self.assertEqual(res_orders.status_code, 200)
        self.assertEqual(res_orders.context["page_obj"].number, 2)
        self.assertContains(res_orders, "status=pending")

        res_team = self.client.get("/en/dashboard/team/?role=assistant&page=2", HTTP_HOST="localhost")
        self.assertEqual(res_team.status_code, 200)
        self.assertEqual(res_team.context["page_obj"].number, 2)
        self.assertContains(res_team, "role=assistant")


class DashboardCustomersPhase4Tests(TestCase):
    def setUp(self):
        User = get_user_model()
        self.super_user = User.objects.create_superuser(
            username="p4_super", email="p4_super@example.com", password="StrongPass!123"
        )
        self.super_profile = get_admin_profile(self.super_user)

        self.admin_with_perm = create_team_member(
            actor_profile=self.super_profile,
            username="p4_admin_yes",
            email="p4_admin_yes@example.com",
            first_name="Admin",
            last_name="WithCust",
            password="StrongPass!123",
            role=AdminProfile.Role.ADMIN,
            permissions={"can_view_customers": True, "can_manage_orders": False},
        ).user
        self.admin_with_both = create_team_member(
            actor_profile=self.super_profile,
            username="p4_admin_both",
            email="p4_admin_both@example.com",
            first_name="Admin",
            last_name="Both",
            password="StrongPass!123",
            role=AdminProfile.Role.ADMIN,
            permissions={"can_view_customers": True, "can_manage_orders": True},
        ).user
        self.admin_no_perm = create_team_member(
            actor_profile=self.super_profile,
            username="p4_admin_no",
            email="p4_admin_no@example.com",
            first_name="Admin",
            last_name="NoCust",
            password="StrongPass!123",
            role=AdminProfile.Role.ADMIN,
            permissions={"can_manage_products": True, "can_view_customers": False},
        ).user
        self.assistant_with_perm = create_team_member(
            actor_profile=self.super_profile,
            username="p4_asst_yes",
            email="p4_asst_yes@example.com",
            first_name="Asst",
            last_name="WithCust",
            password="StrongPass!123",
            role=AdminProfile.Role.ASSISTANT,
            permissions={"can_view_customers": True},
        ).user
        self.assistant_no_perm = create_team_member(
            actor_profile=self.super_profile,
            username="p4_asst_no",
            email="p4_asst_no@example.com",
            first_name="Asst",
            last_name="NoCust",
            password="StrongPass!123",
            role=AdminProfile.Role.ASSISTANT,
            permissions={"can_manage_orders": True, "can_view_customers": False},
        ).user

        from apps.customers.services import register_customer

        self.cust_a = register_customer(
            email="nadia.sinai@example.com",
            password="CustomerPass!123",
            full_name="Nadia Hassan",
            phone="01061015541",
            default_address="Tarabin Street 4",
            city_area="Nuweiba",
        )
        self.cust_b = register_customer(
            email="tarek.oasis@example.com",
            password="CustomerPass!123",
            full_name="Tarek Salem",
            phone="01234567890",
            default_address="Oasis Road",
            city_area="Dahab",
        )

        # Exact metrics on Customer A: 3 Delivered + 1 Cancelled + 1 Pending
        self.delivered_1 = Order.objects.create(
            customer=self.cust_a.user,
            customer_name="Nadia Hassan",
            customer_phone="+201061015541",
            delivery_address="Tarabin Street 4",
            total_amount=Decimal("120.50"),
            status=Order.Status.DELIVERED,
        )
        self.delivered_2 = Order.objects.create(
            customer=self.cust_a.user,
            customer_name="Nadia Hassan",
            customer_phone="+201061015541",
            delivery_address="Tarabin Street 4",
            total_amount=Decimal("79.50"),
            status=Order.Status.DELIVERED,
        )
        self.delivered_3 = Order.objects.create(
            customer=self.cust_a.user,
            customer_name="Nadia Hassan",
            customer_phone="+201061015541",
            delivery_address="Tarabin Street 4",
            total_amount=Decimal("50.25"),
            status=Order.Status.DELIVERED,
        )
        Order.objects.create(
            customer=self.cust_a.user,
            customer_name="Nadia Hassan",
            customer_phone="+201061015541",
            delivery_address="Tarabin Street 4",
            total_amount=Decimal("500.00"),
            status=Order.Status.CANCELLED,
        )
        Order.objects.create(
            customer=self.cust_a.user,
            customer_name="Nadia Hassan",
            customer_phone="+201061015541",
            delivery_address="Tarabin Street 4",
            total_amount=Decimal("300.00"),
            status=Order.Status.PENDING,
        )
        # Guest order with the exact same phone MUST NOT be counted in Customer A totals
        Order.objects.create(
            customer=None,
            customer_name="Guest Same Phone",
            customer_phone="+201061015541",
            delivery_address="Nuweiba Port",
            total_amount=Decimal("999.00"),
            status=Order.Status.DELIVERED,
        )

    def test_customer_rbac_list_detail_toggle_and_sidebar_visibility(self):
        list_url = "/en/dashboard/customers/"
        detail_url = f"/en/dashboard/customers/{self.cust_a.pk}/"
        toggle_url = f"/en/dashboard/customers/{self.cust_a.pk}/toggle-active/"
        order_url = f"/en/dashboard/orders/{self.delivered_1.pk}/"

        # Super Admin: full access + sidebar link + order links + toggle allowed
        self.client.force_login(self.super_user)
        res_super_list = self.client.get(list_url, HTTP_HOST="localhost")
        self.assertEqual(res_super_list.status_code, 200)
        self.assertContains(res_super_list, list_url)
        self.assertContains(res_super_list, "nadia.sinai@example.com")
        self.assertContains(res_super_list, "+201061015541")

        res_super_detail = self.client.get(detail_url, HTTP_HOST="localhost")
        self.assertEqual(res_super_detail.status_code, 200)
        self.assertContains(res_super_detail, order_url)

        # Admin WITHOUT flag: 403 on every Customers URL, and sidebar link hidden on overview
        self.client.force_login(self.admin_no_perm)
        res_over_no = self.client.get("/en/dashboard/", HTTP_HOST="localhost")
        self.assertEqual(res_over_no.status_code, 200)
        self.assertNotContains(res_over_no, list_url)
        self.assertEqual(self.client.get(list_url, HTTP_HOST="localhost").status_code, 403)
        self.assertEqual(self.client.get(detail_url, HTTP_HOST="localhost").status_code, 403)
        self.assertEqual(self.client.post(toggle_url, HTTP_HOST="localhost").status_code, 403)

        # Admin WITH flag (without can_manage_orders): 200 list/detail, FULL unmasked email/phone, no order links, 403 on toggle
        self.client.force_login(self.admin_with_perm)
        res_adm_list = self.client.get(list_url, HTTP_HOST="localhost")
        self.assertEqual(res_adm_list.status_code, 200)
        self.assertContains(res_adm_list, list_url)
        self.assertContains(res_adm_list, "nadia.sinai@example.com")
        self.assertContains(res_adm_list, "+201061015541")

        res_adm_detail = self.client.get(detail_url, HTTP_HOST="localhost")
        self.assertEqual(res_adm_detail.status_code, 200)
        self.assertContains(res_adm_detail, self.delivered_1.order_number)
        self.assertNotContains(res_adm_detail, order_url)
        self.assertEqual(self.client.post(toggle_url, HTTP_HOST="localhost").status_code, 403)

        # Admin WITH both flags sees order detail links
        self.client.force_login(self.admin_with_both)
        res_adm_both_detail = self.client.get(detail_url, HTTP_HOST="localhost")
        self.assertEqual(res_adm_both_detail.status_code, 200)
        self.assertContains(res_adm_both_detail, order_url)

        # Assistant WITHOUT flag: 403 everywhere + hidden in sidebar
        self.client.force_login(self.assistant_no_perm)
        res_asst_over = self.client.get("/en/dashboard/", HTTP_HOST="localhost")
        self.assertEqual(res_asst_over.status_code, 200)
        self.assertNotContains(res_asst_over, list_url)
        self.assertEqual(self.client.get(list_url, HTTP_HOST="localhost").status_code, 403)
        self.assertEqual(self.client.get(detail_url, HTTP_HOST="localhost").status_code, 403)
        self.assertEqual(self.client.post(toggle_url, HTTP_HOST="localhost").status_code, 403)

        # Assistant WITH flag: 200 list/detail, 403 toggle, no order links
        self.client.force_login(self.assistant_with_perm)
        self.assertEqual(self.client.get(list_url, HTTP_HOST="localhost").status_code, 200)
        res_asst_detail = self.client.get(detail_url, HTTP_HOST="localhost")
        self.assertEqual(res_asst_detail.status_code, 200)
        self.assertNotContains(res_asst_detail, order_url)
        self.assertEqual(self.client.post(toggle_url, HTTP_HOST="localhost").status_code, 403)

    def test_team_form_subset_rule_and_crafted_post_for_can_view_customers(self):
        create_url = "/en/dashboard/team/create/"

        # Super Admin sees toggle and can grant it to an Admin and Assistant
        self.client.force_login(self.super_user)
        res_super_get = self.client.get(create_url, HTTP_HOST="localhost")
        self.assertContains(res_super_get, 'name="can_view_customers"')

        res_grant_admin = self.client.post(
            create_url,
            {
                "username": "granted_admin",
                "email": "granted_admin@example.com",
                "first_name": "Grant",
                "last_name": "Admin",
                "password": "StrongPass!123",
                "role": AdminProfile.Role.ADMIN,
                "is_active": "on",
                "can_view_customers": "on",
            },
            HTTP_HOST="localhost",
        )
        self.assertEqual(res_grant_admin.status_code, 302)
        self.assertTrue(
            AdminProfile.objects.get(user__username="granted_admin").can_view_customers
        )

        # Admin WITHOUT can_view_customers: toggle hidden from form & crafted POST rejected
        self.client.force_login(self.admin_no_perm)
        res_no_get = self.client.get(create_url, HTTP_HOST="localhost")
        self.assertEqual(res_no_get.status_code, 200)
        self.assertIn("can_view_customers", res_no_get.context["form"].disabled_perm_fields)
        self.assertNotContains(res_no_get, 'name="can_view_customers"')

        res_crafted = self.client.post(
            create_url,
            {
                "username": "crafted_asst",
                "email": "crafted_asst@example.com",
                "first_name": "Crafted",
                "last_name": "Asst",
                "password": "StrongPass!123",
                "role": AdminProfile.Role.ASSISTANT,
                "is_active": "on",
                "can_view_customers": "on",
            },
            HTTP_HOST="localhost",
        )
        self.assertEqual(res_crafted.status_code, 200)
        self.assertFalse(res_crafted.context["form"].is_valid())
        self.assertFalse(get_user_model().objects.filter(username="crafted_asst").exists())

        # Admin WITH can_view_customers can grant it to an Assistant, CANNOT grant Admin role
        self.client.force_login(self.admin_with_perm)
        res_yes_get = self.client.get(create_url, HTTP_HOST="localhost")
        self.assertContains(res_yes_get, 'name="can_view_customers"')

        res_asst_ok = self.client.post(
            create_url,
            {
                "username": "delegated_asst",
                "email": "delegated_asst@example.com",
                "first_name": "Delegated",
                "last_name": "Asst",
                "password": "StrongPass!123",
                "role": AdminProfile.Role.ASSISTANT,
                "is_active": "on",
                "can_view_customers": "on",
            },
            HTTP_HOST="localhost",
        )
        self.assertEqual(res_asst_ok.status_code, 302)
        self.assertTrue(
            AdminProfile.objects.get(user__username="delegated_asst").can_view_customers
        )

        res_admin_blocked = self.client.post(
            create_url,
            {
                "username": "illegal_admin",
                "email": "illegal_admin@example.com",
                "password": "StrongPass!123",
                "role": AdminProfile.Role.ADMIN,
                "is_active": "on",
                "can_view_customers": "on",
            },
            HTTP_HOST="localhost",
        )
        self.assertEqual(res_admin_blocked.status_code, 200)
        self.assertFalse(get_user_model().objects.filter(username="illegal_admin").exists())

    def test_staff_never_appear_in_customers_and_return_404_on_customer_urls(self):
        from apps.customers.models import CustomerProfile

        # Even if bad data attaches a CustomerProfile to a staff user, filters exclude them completely
        CustomerProfile.objects.create(user=self.admin_no_perm, phone="+201099988877")
        self.client.force_login(self.super_user)
        res_list = self.client.get("/en/dashboard/customers/", HTTP_HOST="localhost")
        self.assertEqual(res_list.status_code, 200)
        self.assertNotContains(res_list, "p4_admin_no@example.com")

        bad_cp = CustomerProfile.objects.get(user=self.admin_no_perm)
        self.assertEqual(
            self.client.get(f"/en/dashboard/customers/{bad_cp.pk}/", HTTP_HOST="localhost").status_code,
            404,
        )
        self.assertEqual(
            self.client.post(
                f"/en/dashboard/customers/{bad_cp.pk}/toggle-active/", HTTP_HOST="localhost"
            ).status_code,
            404,
        )

    def test_customer_metrics_orders_count_total_spent_and_empty_last_order(self):
        self.client.force_login(self.super_user)
        res = self.client.get("/en/dashboard/customers/", HTTP_HOST="localhost")
        self.assertEqual(res.status_code, 200)
        rows = {c.pk: c for c in res.context["customers"]}

        row_a = rows[self.cust_a.pk]
        self.assertEqual(row_a.orders_count, 5)
        self.assertEqual(row_a.total_spent, Decimal("250.25"))
        self.assertIsNotNone(row_a.last_order_at)

        row_b = rows[self.cust_b.pk]
        self.assertEqual(row_b.orders_count, 0)
        self.assertEqual(row_b.total_spent, Decimal("0.00"))
        self.assertIsNone(row_b.last_order_at)

    def test_super_admin_deactivate_invalidates_existing_session_and_blocks_login(self):
        from django.test import Client

        # Separate client session for Customer A
        cust_client = Client(HTTP_HOST="localhost")
        res_login = cust_client.post(
            "/en/account/login/",
            {"email": "nadia.sinai@example.com", "password": "CustomerPass!123"},
        )
        self.assertEqual(res_login.status_code, 302)
        self.assertEqual(cust_client.get("/en/account/").status_code, 200)

        # GET on toggle is rejected (405)
        self.client.force_login(self.super_user)
        toggle_url = f"/en/dashboard/customers/{self.cust_a.pk}/toggle-active/"
        self.assertEqual(self.client.get(toggle_url, HTTP_HOST="localhost").status_code, 405)

        # Super Admin deactivates Customer A
        res_deact = self.client.post(toggle_url, HTTP_HOST="localhost")
        self.assertEqual(res_deact.status_code, 302)
        self.cust_a.user.refresh_from_db()
        self.assertFalse(self.cust_a.user.is_active)

        # Existing logged-in session MUST stop working on the very next request
        res_next = cust_client.get("/en/account/")
        self.assertEqual(res_next.status_code, 302)
        self.assertIn("/en/account/login/", res_next["Location"])

        # Re-login is also rejected
        res_relogin = cust_client.post(
            "/en/account/login/",
            {"email": "nadia.sinai@example.com", "password": "CustomerPass!123"},
        )
        self.assertEqual(res_relogin.status_code, 200)

        # Super Admin reactivates Customer A
        self.client.post(toggle_url, HTTP_HOST="localhost")
        self.cust_a.user.refresh_from_db()
        self.assertTrue(self.cust_a.user.is_active)
        res_reactivated = cust_client.post(
            "/en/account/login/",
            {"email": "nadia.sinai@example.com", "password": "CustomerPass!123"},
        )
        self.assertEqual(res_reactivated.status_code, 302)

    def test_customers_search_filter_sort_and_constant_query_count(self):
        from django.db import connection
        from django.test.utils import CaptureQueriesContext
        from apps.customers.services import register_customer

        self.client.force_login(self.super_user)

        # Search by name, email, local 010 phone, and normalized +2010 phone
        for q in ("Nadia", "nadia.sinai@example.com", "01061015541", "+201061015541"):
            res = self.client.get(f"/en/dashboard/customers/?q={q}", HTTP_HOST="localhost")
            pks = [c.pk for c in res.context["customers"]]
            self.assertEqual(pks, [self.cust_a.pk], msg=f"Search failed for q={q}")

        # Give Customer B more orders (count=6) but smaller Delivered spend (Decimal("60.00"))
        for _ in range(6):
            Order.objects.create(
                customer=self.cust_b.user,
                customer_name="Tarek Salem",
                customer_phone="+201234567890",
                delivery_address="Oasis Road",
                total_amount=Decimal("10.00"),
                status=Order.Status.DELIVERED,
            )

        res_top_spent = self.client.get(
            "/en/dashboard/customers/?sort=top_spent", HTTP_HOST="localhost"
        )
        self.assertEqual(
            [c.pk for c in res_top_spent.context["customers"][:2]],
            [self.cust_a.pk, self.cust_b.pk],
        )

        res_most_orders = self.client.get(
            "/en/dashboard/customers/?sort=most_orders", HTTP_HOST="localhost"
        )
        self.assertEqual(
            [c.pk for c in res_most_orders.context["customers"][:2]],
            [self.cust_b.pk, self.cust_a.pk],
        )

        # Status filter + pagination preservation
        self.cust_b.user.is_active = False
        self.cust_b.user.save(update_fields=["is_active"])
        res_disabled = self.client.get(
            "/en/dashboard/customers/?status=disabled", HTTP_HOST="localhost"
        )
        self.assertEqual([c.pk for c in res_disabled.context["customers"]], [self.cust_b.pk])

        # Constant query count check (2 customers vs 12 customers)
        with CaptureQueriesContext(connection) as ctx_small:
            res_small = self.client.get("/en/dashboard/customers/", HTTP_HOST="localhost")
            self.assertEqual(res_small.status_code, 200)

        for idx in range(10):
            c = register_customer(
                email=f"scale_cust_{idx}@example.com",
                password="CustomerPass!123",
                full_name=f"Scale Customer {idx}",
                phone=f"010100000{idx:02d}",
            )
            Order.objects.create(
                customer=c.user,
                customer_name=f"Scale Customer {idx}",
                customer_phone=c.phone,
                delivery_address="Nuweiba",
                total_amount=Decimal("25.00"),
                status=Order.Status.DELIVERED,
            )

        with CaptureQueriesContext(connection) as ctx_large:
            res_large = self.client.get("/en/dashboard/customers/", HTTP_HOST="localhost")
            self.assertEqual(res_large.status_code, 200)

        self.assertEqual(len(ctx_small), len(ctx_large))
        self.assertLessEqual(len(ctx_large), 8)


class DashboardSecurityPhase5Tests(TestCase):
    def setUp(self):
        User = get_user_model()
        self.super_user = User.objects.create_superuser(
            username="p5_super", email="p5_super@example.com", password="StrongPass!123"
        )
        self.super_profile = get_admin_profile(self.super_user)
        self.category = Category.objects.create(name_en="Honey", name_ar="عسل")
        self.unit = MeasurementUnit.objects.create(
            name_en="Jar", name_ar="برطمان", symbol_en="jar", symbol_ar="برطمان"
        )

    def test_team_password_forms_enforce_django_password_validators(self):
        self.client.force_login(self.super_user)

        # Reject numeric-only & common passwords on create
        for weak_pw in ("12345678", "password"):
            res = self.client.post(
                reverse("dashboard:team_create"),
                {
                    "username": "weak_staff",
                    "email": "weak@example.com",
                    "first_name": "Weak",
                    "last_name": "Staff",
                    "password": weak_pw,
                    "role": AdminProfile.Role.ASSISTANT,
                    "is_active": "on",
                },
                HTTP_HOST="localhost",
            )
            self.assertEqual(res.status_code, 200)
            self.assertFalse(res.context["form"].is_valid())
            self.assertIn("password", res.context["form"].errors)
            self.assertFalse(get_user_model().objects.filter(username="weak_staff").exists())

        # Create valid staff then reject weak password on edit
        staff_profile = create_team_member(
            actor_profile=self.super_profile,
            username="valid_staff_p5",
            email="validp5@example.com",
            first_name="Valid",
            last_name="Staff",
            password="StrongPass!123",
            role=AdminProfile.Role.ASSISTANT,
            permissions={"can_manage_products": True},
        )
        res_edit = self.client.post(
            reverse("dashboard:team_edit", args=[staff_profile.pk]),
            {
                "email": "validp5@example.com",
                "first_name": "Valid",
                "last_name": "Staff",
                "new_password": "12345678",
                "role": AdminProfile.Role.ASSISTANT,
                "is_active": "on",
            },
            HTTP_HOST="localhost",
        )
        self.assertEqual(res_edit.status_code, 200)
        self.assertFalse(res_edit.context["form"].is_valid())
        self.assertIn("new_password", res_edit.context["form"].errors)

    def test_catalog_forms_validate_image_type_and_size(self):
        import io
        from PIL import Image
        from django.core.files.uploadedfile import SimpleUploadedFile
        from apps.dashboard.forms import CategoryForm, ProductForm

        base_prod_data = {
            "category": self.category.pk,
            "unit": self.unit.pk,
            "sku": "LF-IMG-1",
            "name_en": "Sinai Honey",
            "name_ar": "عسل سيناء",
            "description_en": "Pure honey",
            "description_ar": "عسل صافي",
            "price": "250.00",
            "stock_quantity": 5,
            "is_active": "on",
        }

        # 1) Forged non-image bytes with .jpg extension -> rejected
        forged_jpg = SimpleUploadedFile("evil.jpg", b"<svg onload=alert(1)></svg>", content_type="image/jpeg")
        form_forged = ProductForm(data=base_prod_data, files={"image": forged_jpg})
        self.assertFalse(form_forged.is_valid())
        self.assertIn("image", form_forged.errors)

        # 2) Valid GIF (disallowed extension / image format) -> rejected on CategoryForm too
        gif_buf = io.BytesIO()
        Image.new("RGB", (10, 10), "green").save(gif_buf, format="GIF")
        gif_file = SimpleUploadedFile("cat.gif", gif_buf.getvalue(), content_type="image/gif")
        form_gif = CategoryForm(
            data={"name_en": "CatX", "name_ar": "قسم", "display_order": 1, "is_active": "on"},
            files={"image": gif_file},
        )
        self.assertFalse(form_gif.is_valid())
        self.assertIn("image", form_gif.errors)

        # 3) Oversized file (> 5 MB) -> rejected
        png_buf = io.BytesIO()
        Image.new("RGB", (10, 10), "green").save(png_buf, format="PNG")
        valid_png_bytes = png_buf.getvalue()
        oversized = SimpleUploadedFile("huge.png", valid_png_bytes, content_type="image/png")
        oversized.size = (5 * 1024 * 1024) + 1
        form_huge = ProductForm(data=base_prod_data, files={"image": oversized})
        self.assertFalse(form_huge.is_valid())
        self.assertIn("image", form_huge.errors)

        # 4) Valid PNG -> accepted cleanly
        ok_png = SimpleUploadedFile("valid.png", valid_png_bytes, content_type="image/png")
        form_ok = ProductForm(data=base_prod_data, files={"image": ok_png})
        self.assertTrue(form_ok.is_valid(), form_ok.errors)

    def test_production_hsts_and_proxy_ssl_header_are_env_driven(self):
        import importlib
        import os
        import sys
        from unittest import mock
        from config.settings import base as base_settings

        orig_middleware = list(base_settings.MIDDLEWARE)
        had_prod = "config.settings.production" in sys.modules
        try:
            with mock.patch.dict(
                os.environ,
                {"DJANGO_SECRET_KEY": "dummy-test-key"},
                clear=False,
            ):
                os.environ.pop("SECURE_HSTS_SECONDS", None)
                os.environ.pop("BEHIND_TRUSTED_PROXY", None)
                sys.modules.pop("config.settings.production", None)
                production = importlib.import_module("config.settings.production")
                self.assertEqual(production.SECURE_HSTS_SECONDS, 0)
                self.assertIsNone(production.SECURE_PROXY_SSL_HEADER)

            with mock.patch.dict(
                os.environ,
                {
                    "DJANGO_SECRET_KEY": "dummy-test-key",
                    "SECURE_HSTS_SECONDS": "31536000",
                    "BEHIND_TRUSTED_PROXY": "True",
                },
                clear=False,
            ):
                sys.modules.pop("config.settings.production", None)
                production = importlib.import_module("config.settings.production")
                self.assertEqual(production.SECURE_HSTS_SECONDS, 31536000)
                self.assertEqual(
                    production.SECURE_PROXY_SSL_HEADER,
                    ("HTTP_X_FORWARDED_PROTO", "https"),
                )
        finally:
            if not had_prod:
                sys.modules.pop("config.settings.production", None)
            base_settings.MIDDLEWARE[:] = orig_middleware


class LocalizationPhase5A2Tests(TestCase):
    def setUp(self):
        User = get_user_model()
        self.super_user = User.objects.create_superuser(
            username="i18n_super", email="i18nsuper@example.com", password="StrongPass!123"
        )
        self.super_profile = get_admin_profile(self.super_user)
        create_team_member(
            actor_profile=self.super_profile,
            username="i18n_admin",
            email="i18nadmin@example.com",
            first_name="Admin",
            last_name="I18n",
            password="StrongPass!123",
            role=AdminProfile.Role.ADMIN,
            permissions={"can_manage_orders": True},
        )
        create_team_member(
            actor_profile=self.super_profile,
            username="i18n_asst",
            email="i18nasst@example.com",
            first_name="Asst",
            last_name="I18n",
            password="StrongPass!123",
            role=AdminProfile.Role.ASSISTANT,
            permissions={"can_manage_products": True},
        )

        from apps.customers.services import register_customer

        self.customer = register_customer(
            email="i18n_buyer@example.com",
            password="StrongPass!123",
            full_name="Salma Sinai",
            phone="01061015541",
            default_address="Nuweiba Beach",
        )
        self.category = Category.objects.create(name_en="Herbs", name_ar="أعشاب")
        self.unit = MeasurementUnit.objects.create(
            name_en="Bunch", name_ar="حزمة", symbol_en="bunch", symbol_ar="حزمة"
        )
        self.product = Product.objects.create(
            category=self.category,
            unit=self.unit,
            sku="LF-I18N-1",
            name_en="Sinai Sage",
            name_ar="مريمية سيناء",
            price=Decimal("45.00"),
            stock_quantity=10,
            is_active=True,
        )
        self.order = Order.objects.create(
            customer=self.customer.user,
            customer_name="Salma Sinai",
            customer_phone="+201061015541",
            delivery_address="Nuweiba Beach",
            total_amount=Decimal("90.00"),
            status=Order.Status.OUT_FOR_DELIVERY,
            payment_method=Order.PaymentMethod.COD,
        )
        OrderItem.objects.create(
            order=self.order,
            product=self.product,
            product_name_en=self.product.name_en,
            product_name_ar=self.product.name_ar,
            unit_label_en=self.unit.symbol_en,
            unit_label_ar=self.unit.symbol_ar,
            unit_price=Decimal("45.00"),
            quantity=2,
            line_total=Decimal("90.00"),
        )

    def test_shared_label_helper_preserves_codes_and_localizes_en_ar(self):
        from apps.core.labels import (
            get_order_status_choices,
            get_order_status_label,
            get_payment_method_label,
            get_staff_role_choices,
            get_staff_role_label,
        )

        self.assertEqual(get_order_status_label("pending", lang="en"), "Pending Confirmation")
        self.assertEqual(get_order_status_label("pending", lang="ar"), "قيد التأكيد")
        self.assertEqual(get_order_status_label("out_for_delivery", lang="ar"), "جاري التوصيل")
        self.assertEqual(get_payment_method_label("cod", lang="en"), "Cash on Delivery")
        self.assertEqual(get_payment_method_label("cod", lang="ar"), "الدفع عند الاستلام")
        self.assertEqual(get_staff_role_label("super_admin", lang="en"), "Super Admin")
        self.assertEqual(get_staff_role_label("super_admin", lang="ar"), "مدير عام")
        self.assertEqual(get_staff_role_label("admin", lang="ar"), "مشرف")
        self.assertEqual(get_staff_role_label("assistant", lang="ar"), "مساعد")

        ar_statuses = get_order_status_choices(lang="ar")
        self.assertEqual([code for code, _ in ar_statuses], ["pending", "confirmed", "out_for_delivery", "delivered", "cancelled"])
        ar_roles = get_staff_role_choices(lang="ar")
        self.assertEqual([code for code, _ in ar_roles], ["super_admin", "admin", "assistant"])

    def test_dashboard_labels_forms_filters_and_whatsapp_in_ar_and_en(self):
        from urllib.parse import quote

        self.client.force_login(self.super_user)

        # Arabic dashboard overview, orders list (+ status filter param), order detail (+ WhatsApp), customer detail, team list & form
        ar_over = self.client.get("/ar/dashboard/", HTTP_HOST="localhost")
        self.assertContains(ar_over, "مدير عام")
        self.assertContains(ar_over, "جاري التوصيل")
        self.assertNotContains(ar_over, "Out for Delivery")

        ar_orders = self.client.get("/ar/dashboard/orders/?status=out_for_delivery", HTTP_HOST="localhost")
        self.assertEqual(ar_orders.status_code, 200)
        self.assertContains(ar_orders, "قيد التأكيد")
        self.assertContains(ar_orders, "جاري التوصيل")
        self.assertContains(ar_orders, "الدفع عند الاستلام")
        self.assertNotContains(ar_orders, "Cash on Delivery")
        self.assertNotContains(ar_orders, "Pending Confirmation")

        ar_od = self.client.get(f"/ar/dashboard/orders/{self.order.pk}/", HTTP_HOST="localhost")
        self.assertContains(ar_od, "جاري التوصيل")
        self.assertContains(ar_od, "الدفع عند الاستلام")
        self.assertIn(quote("جاري التوصيل"), ar_od.context["customer_whatsapp_url"])
        self.assertIn(quote("الدفع عند الاستلام"), ar_od.context["customer_whatsapp_url"])

        ar_cust = self.client.get(f"/ar/dashboard/customers/{self.customer.pk}/", HTTP_HOST="localhost")
        self.assertContains(ar_cust, "جاري التوصيل")
        self.assertNotContains(ar_cust, "Out for Delivery")

        ar_team = self.client.get("/ar/dashboard/team/?role=assistant", HTTP_HOST="localhost")
        self.assertContains(ar_team, "مدير عام")
        self.assertContains(ar_team, "مشرف")
        self.assertContains(ar_team, "مساعد")
        self.assertNotContains(ar_team, "Assistant")

        ar_team_form = self.client.get("/ar/dashboard/team/create/", HTTP_HOST="localhost")
        self.assertContains(ar_team_form, '<option value="super_admin">مدير عام</option>')
        self.assertContains(ar_team_form, '<option value="assistant">مساعد</option>')

        # English dashboard keeps English labels intact
        en_orders = self.client.get("/en/dashboard/orders/?status=out_for_delivery", HTTP_HOST="localhost")
        self.assertContains(en_orders, "Super Admin")
        self.assertContains(en_orders, "Pending Confirmation")
        self.assertContains(en_orders, "Out for Delivery")
        self.assertContains(en_orders, "Cash on Delivery")

        en_team = self.client.get("/en/dashboard/team/?role=assistant", HTTP_HOST="localhost")
        self.assertContains(en_team, "Assistant")
        self.assertNotContains(en_team, "مساعد")

    def test_storefront_account_whatsapp_and_emails_in_ar_and_en(self):
        from urllib.parse import quote
        from django.core import mail
        from django.core.cache import cache

        cache.clear()
        self.client.force_login(self.customer.user)

        # Arabic customer account + order detail + WhatsApp + order confirmation + checkout
        ar_acc = self.client.get("/ar/account/", HTTP_HOST="localhost")
        self.assertContains(ar_acc, "جاري التوصيل")

        ar_ord = self.client.get(f"/ar/account/orders/{self.order.order_number}/", HTTP_HOST="localhost")
        self.assertContains(ar_ord, "جاري التوصيل")
        self.assertContains(ar_ord, "الدفع عند الاستلام")
        self.assertIn(quote("جاري التوصيل"), ar_ord.context["whatsapp_url"])

        ar_conf = self.client.get(f"/ar/order/{self.order.order_number}/", HTTP_HOST="localhost")
        self.assertContains(ar_conf, "الدفع عند الاستلام")
        self.assertIn(quote("الدفع عند الاستلام"), ar_conf.context["whatsapp_url"])

        self.client.post(f"/ar/cart/add/{self.product.pk}/", {"quantity": 1}, HTTP_HOST="localhost")
        ar_chk = self.client.get("/ar/checkout/", HTTP_HOST="localhost")
        self.assertContains(ar_chk, "الدفع عند الاستلام")
        self.assertNotContains(ar_chk, "(Cash on Delivery)")

        # English counterparts remain English
        en_ord = self.client.get(f"/en/account/orders/{self.order.order_number}/", HTTP_HOST="localhost")
        self.assertContains(en_ord, "Out for Delivery")
        self.assertContains(en_ord, "Cash on Delivery")
        self.assertIn(quote("Out for Delivery"), en_ord.context["whatsapp_url"])

        # Bilingual password reset emails
        mail.outbox.clear()
        self.client.logout()
        self.client.post("/ar/account/password-reset/", {"email": "i18n_buyer@example.com"}, HTTP_HOST="localhost")
        self.assertEqual(len(mail.outbox), 1)
        self.assertIn("إعادة تعيين كلمة المرور", mail.outbox[0].subject)
        self.assertIn("فريق مزرعة ليلى", mail.outbox[0].body)

        cache.clear()
        self.client.post("/en/account/password-reset/", {"email": "i18n_buyer@example.com"}, HTTP_HOST="localhost")
        self.assertEqual(len(mail.outbox), 2)
        self.assertIn("Password Reset", mail.outbox[1].subject)
        self.assertIn("Layla Farm Team", mail.outbox[1].body)


class StoreReportsPhaseR1Tests(TestCase):
    def setUp(self):
        User = get_user_model()
        self.super_user = User.objects.create_superuser(
            username="r1_super", email="r1super@example.com", password="StrongPass!123"
        )
        self.super_profile = get_admin_profile(self.super_user)
        self.admin_no_rep = create_team_member(
            actor_profile=self.super_profile,
            username="r1_admin_no",
            email="r1adminno@example.com",
            first_name="Admin",
            last_name="NoRep",
            password="StrongPass!123",
            role=AdminProfile.Role.ADMIN,
            permissions={"can_manage_products": True, "can_view_reports": False},
        ).user
        self.admin_with_rep = create_team_member(
            actor_profile=self.super_profile,
            username="r1_admin_yes",
            email="r1adminyes@example.com",
            first_name="Admin",
            last_name="WithRep",
            password="StrongPass!123",
            role=AdminProfile.Role.ADMIN,
            permissions={"can_view_reports": True},
        ).user

        self.cat = Category.objects.create(name_en="Harvest", name_ar="محاصيل")
        self.unit = MeasurementUnit.objects.create(
            name_en="Kilogram", name_ar="كيلو", symbol_en="kg", symbol_ar="كجم"
        )
        self.prod_mint = Product.objects.create(
            category=self.cat,
            unit=self.unit,
            sku="LF-R1-1",
            name_en="Mint",
            name_ar="نعناع",
            price=Decimal("30.00"),
            stock_quantity=0,  # out of stock
            is_active=True,
        )
        self.prod_honey = Product.objects.create(
            category=self.cat,
            unit=self.unit,
            sku="LF-R1-2",
            name_en="Honey",
            name_ar="عسل",
            price=Decimal("200.00"),
            stock_quantity=5,  # low stock at default threshold=5
            is_active=True,
        )
        self.prod_dates = Product.objects.create(
            category=self.cat,
            unit=self.unit,
            sku="LF-R1-3",
            name_en="Dates",
            name_ar="تمر",
            price=Decimal("80.00"),
            stock_quantity=12,  # healthy at 5, low stock at 12
            is_active=True,
        )

    def test_team_form_can_view_reports_toggle_and_crafted_post_guard(self):
        create_url = "/en/dashboard/team/create/"

        # Super Admin sees toggle and can grant it
        self.client.force_login(self.super_user)
        res_sa = self.client.get(create_url, HTTP_HOST="localhost")
        self.assertContains(res_sa, 'name="can_view_reports"')

        # Admin without flag: toggle hidden & crafted POST rejected
        self.client.force_login(self.admin_no_rep)
        res_no = self.client.get(create_url, HTTP_HOST="localhost")
        self.assertNotContains(res_no, 'name="can_view_reports"')
        self.assertIn("can_view_reports", res_no.context["form"].disabled_perm_fields)

        res_crafted = self.client.post(
            create_url,
            {
                "username": "r1_crafted_asst",
                "password": "StrongPass!123",
                "role": AdminProfile.Role.ASSISTANT,
                "is_active": "on",
                "can_view_reports": "on",
            },
            HTTP_HOST="localhost",
        )
        self.assertEqual(res_crafted.status_code, 200)
        self.assertFalse(res_crafted.context["form"].is_valid())
        self.assertFalse(get_user_model().objects.filter(username="r1_crafted_asst").exists())

        # Admin WITH flag sees toggle and can grant it to an Assistant
        self.client.force_login(self.admin_with_rep)
        res_yes = self.client.get(create_url, HTTP_HOST="localhost")
        self.assertContains(res_yes, 'name="can_view_reports"')
        res_grant = self.client.post(
            create_url,
            {
                "username": "r1_granted_asst",
                "password": "StrongPass!123",
                "role": AdminProfile.Role.ASSISTANT,
                "is_active": "on",
                "can_view_reports": "on",
            },
            HTTP_HOST="localhost",
        )
        self.assertEqual(res_grant.status_code, 302)
        self.assertTrue(AdminProfile.objects.get(user__username="r1_granted_asst").can_view_reports)

    def test_store_reports_aggregation_timezone_revenue_snapshots_customers_and_stock(self):
        from datetime import datetime
        from zoneinfo import ZoneInfo
        from apps.customers.services import register_customer
        from apps.dashboard.reports_services import build_store_report

        cairo = ZoneInfo("Africa/Cairo")
        reg_cust = register_customer(
            email="r1_cust@example.com",
            password="StrongPass!123",
            full_name="Salma Registered",
            phone="01126316210",
        )

        # Helper to set exact created_at & delivered_at without modifying production paths
        def make_order(*, customer=None, name, phone, status, total, created_cairo, delivered_cairo=None, items=()):
            o = Order.objects.create(
                customer=customer,
                customer_name=name,
                customer_phone=phone,
                delivery_address="Nuweiba",
                total_amount=total,
                status=status,
                delivered_at=delivered_cairo,
            )
            Order.objects.filter(pk=o.pk).update(created_at=created_cairo, delivered_at=delivered_cairo)
            for prod, qty, unit_price in items:
                OrderItem.objects.create(
                    order=o,
                    product=prod,
                    product_name_en=prod.name_en,
                    product_name_ar=prod.name_ar,
                    unit_label_en=self.unit.symbol_en,
                    unit_label_ar=self.unit.symbol_ar,
                    unit_price=unit_price,
                    quantity=qty,
                    line_total=unit_price * qty,
                )
            return o

        # 2026-12-22 23:55 Cairo (is 21:55 UTC) -> MUST fall in 2026-12-22 Cairo!
        # Same customer across guest (01126316210) and registered (+201126316210) -> groups to +201126316210
        make_order(
            customer=None,
            name="Salma Guest",
            phone="01126316210",
            status=Order.Status.DELIVERED,
            total=Decimal("60.00"),
            created_cairo=datetime(2026, 12, 22, 23, 55, 0, tzinfo=cairo),
            delivered_cairo=datetime(2026, 12, 22, 23, 58, 0, tzinfo=cairo),
            items=[(self.prod_mint, 2, Decimal("30.00"))],
        )
        make_order(
            customer=reg_cust.user,
            name="Salma Registered",
            phone="+201126316210",
            status=Order.Status.CONFIRMED,
            total=Decimal("200.00"),
            created_cairo=datetime(2026, 12, 22, 14, 0, 0, tzinfo=cairo),
            delivered_cairo=None,
            items=[(self.prod_honey, 1, Decimal("200.00"))],
        )
        # Guest order created Dec 22, delivered Dec 23 -> Dec 22 counts order & top customer/product, revenue in Dec 23!
        make_order(
            customer=None,
            name="Omar Guest",
            phone="01099998888",
            status=Order.Status.DELIVERED,
            total=Decimal("30.00"),
            created_cairo=datetime(2026, 12, 22, 18, 0, 0, tzinfo=cairo),
            delivered_cairo=datetime(2026, 12, 23, 10, 0, 0, tzinfo=cairo),
            items=[(self.prod_mint, 1, Decimal("30.00"))],
        )
        # Cancelled order on Dec 22 -> counted under cancelled status ONLY, excluded from top products/customers/revenue
        make_order(
            customer=None,
            name="Cancelled Buyer",
            phone="01200001111",
            status=Order.Status.CANCELLED,
            total=Decimal("500.00"),
            created_cairo=datetime(2026, 12, 22, 12, 0, 0, tzinfo=cairo),
            delivered_cairo=None,
            items=[(self.prod_honey, 2, Decimal("250.00"))],
        )
        # Legacy Delivered order with delivered_at=None -> excluded from dated revenue (no invented date)
        make_order(
            customer=None,
            name="Undated Legacy",
            phone="01511112222",
            status=Order.Status.DELIVERED,
            total=Decimal("999.00"),
            created_cairo=datetime(2026, 12, 22, 10, 0, 0, tzinfo=cairo),
            delivered_cairo=None,
            items=[(self.prod_dates, 1, Decimal("999.00"))],
        )
        # 2026-12-23 00:05 Cairo (still 2026-12-22 22:05 UTC!) -> MUST fall in 2026-12-23, NOT Dec 22!
        make_order(
            customer=None,
            name="Early Dec 23",
            phone="01033334444",
            status=Order.Status.DELIVERED,
            total=Decimal("80.00"),
            created_cairo=datetime(2026, 12, 23, 0, 5, 0, tzinfo=cairo),
            delivered_cairo=datetime(2026, 12, 23, 0, 10, 0, tzinfo=cairo),
            items=[(self.prod_dates, 1, Decimal("80.00"))],
        )

        # Mutate product name & price AFTER orders -> Top Products MUST still report snapshot ("Mint" @ 30.00)!
        self.prod_mint.name_en = "Renamed Mint"
        self.prod_mint.price = Decimal("99.00")
        self.prod_mint.save()

        rep_22 = build_store_report(mode="daily", date_str="2026-12-22")
        self.assertEqual(rep_22["summary"]["total_orders"], 5)
        self.assertEqual(rep_22["summary"]["status_counts"][Order.Status.DELIVERED], 3)
        self.assertEqual(rep_22["summary"]["status_counts"][Order.Status.CONFIRMED], 1)
        self.assertEqual(rep_22["summary"]["status_counts"][Order.Status.CANCELLED], 1)
        # Revenue Dec 22 = ONLY 60.00 (Omar delivered Dec 23; Undated Legacy has delivered_at=None)
        self.assertEqual(rep_22["summary"]["revenue_total"], Decimal("60.00"))
        self.assertEqual(rep_22["summary"]["delivered_revenue_count"], 1)

        # Top Products Dec 22: Mint (2 orders, qty 3, 90.00) ranks #1 ahead of Dates (1 order, 999.00) and Honey (1 order, 200.00 - Cancelled excluded)
        tp_22 = rep_22["top_products"]
        self.assertEqual(tp_22[0]["name_en"], "Mint")
        self.assertEqual(tp_22[0]["order_count"], 2)
        self.assertEqual(tp_22[0]["total_quantity"], 3)
        self.assertEqual(tp_22[0]["total_amount"], Decimal("90.00"))
        self.assertEqual(tp_22[1]["name_en"], "Dates")
        self.assertEqual(tp_22[1]["order_count"], 1)
        self.assertEqual(tp_22[1]["total_amount"], Decimal("999.00"))
        self.assertEqual(tp_22[2]["name_en"], "Honey")
        self.assertEqual(tp_22[2]["order_count"], 1)
        self.assertEqual(tp_22[2]["total_amount"], Decimal("200.00"))

        # Top Customers Dec 22: +201126316210 grouped guest + registered -> 2 orders, 60.00 paid
        tc_22 = rep_22["top_customers"]
        self.assertEqual(tc_22[0]["normalized_phone"], "+201126316210")
        self.assertEqual(tc_22[0]["orders_count"], 2)
        self.assertEqual(tc_22[0]["paid_amount"], Decimal("60.00"))
        self.assertTrue(tc_22[0]["is_registered"])
        # Omar Guest created Dec 22, delivered Dec 23 -> 1 order on Dec 22, 0.00 paid on Dec 22
        omar_row = next(r for r in tc_22 if r["normalized_phone"] == "+201099998888")
        self.assertEqual(omar_row["orders_count"], 1)
        self.assertEqual(omar_row["paid_amount"], Decimal("0.00"))
        # Cancelled buyer excluded
        self.assertFalse(any(r["normalized_phone"] == "+201200001111" for r in tc_22))

        # Daily report Dec 23 includes Omar's Dec 23 delivery (30.00) + Early Dec 23 (80.00) = 110.00
        rep_23 = build_store_report(mode="daily", date_str="2026-12-23")
        self.assertEqual(rep_23["summary"]["total_orders"], 1)
        self.assertEqual(rep_23["summary"]["revenue_total"], Decimal("110.00"))

        # Monthly report 2026-12 combines all Dec orders + Dec delivered revenue (60 + 30 + 80 = 170.00)
        rep_dec = build_store_report(mode="monthly", month_str="2026-12")
        self.assertEqual(rep_dec["summary"]["total_orders"], 6)
        self.assertEqual(rep_dec["summary"]["revenue_total"], Decimal("170.00"))

        # Stock levels at default threshold=5 vs threshold=12
        self.assertEqual(rep_22["low_stock_threshold"], 5)
        self.assertEqual(rep_22["stock"]["out_of_stock_count"], 1)
        self.assertEqual(rep_22["stock"]["low_stock_count"], 1)
        self.assertEqual(rep_22["stock"]["healthy_stock_count"], 1)

        rep_th12 = build_store_report(mode="daily", date_str="2026-12-22", low_stock_threshold="12")
        self.assertEqual(rep_th12["low_stock_threshold"], 12)
        self.assertEqual(rep_th12["stock"]["low_stock_count"], 2)
        self.assertEqual(rep_th12["stock"]["healthy_stock_count"], 0)


class StoreReportsPhaseR2ViewTests(TestCase):
    def setUp(self):
        User = get_user_model()
        self.super_user = User.objects.create_superuser(
            username="r2_super", email="r2super@example.com", password="StrongPass!123"
        )
        self.super_profile = get_admin_profile(self.super_user)
        self.admin_with = create_team_member(
            actor_profile=self.super_profile,
            username="r2_admin_yes",
            email="r2adminyes@example.com",
            first_name="Admin",
            last_name="Reports",
            password="StrongPass!123",
            role=AdminProfile.Role.ADMIN,
            permissions={"can_view_reports": True, "can_view_customers": False},
        ).user
        self.admin_without = create_team_member(
            actor_profile=self.super_profile,
            username="r2_admin_no",
            email="r2adminno@example.com",
            first_name="Admin",
            last_name="NoRep",
            password="StrongPass!123",
            role=AdminProfile.Role.ADMIN,
            permissions={"can_manage_products": True, "can_view_reports": False},
        ).user
        self.asst_with = create_team_member(
            actor_profile=self.super_profile,
            username="r2_asst_yes",
            email="r2asstyes@example.com",
            first_name="Asst",
            last_name="Reports",
            password="StrongPass!123",
            role=AdminProfile.Role.ASSISTANT,
            permissions={"can_view_reports": True},
        ).user
        self.asst_without = create_team_member(
            actor_profile=self.super_profile,
            username="r2_asst_no",
            email="r2asstno@example.com",
            first_name="Asst",
            last_name="NoRep",
            password="StrongPass!123",
            role=AdminProfile.Role.ASSISTANT,
            permissions={"can_manage_orders": True, "can_view_reports": False},
        ).user
        self.customer = User.objects.create_user(
            username="r2_cust", email="r2cust@example.com", password="StrongPass!123", is_staff=False
        )

        self.cat = Category.objects.create(name_en="Greens", name_ar="خضروات")
        self.unit = MeasurementUnit.objects.create(
            name_en="Bunch", name_ar="حزمة", symbol_en="bunch", symbol_ar="حزمة"
        )
        self.product = Product.objects.create(
            category=self.cat,
            unit=self.unit,
            name_en="Sinai Basil",
            name_ar="ريحان سيناء",
            price=Decimal("40.00"),
            stock_quantity=3,
            is_active=True,
        )

    def test_reports_rbac_and_sidebar_visibility(self):
        en_url = "/en/dashboard/reports/"
        ar_url = "/ar/dashboard/reports/"

        # Anonymous -> 302 login
        self.assertEqual(self.client.get(en_url, HTTP_HOST="localhost").status_code, 302)

        # Customer -> 403
        self.client.force_login(self.customer)
        self.assertEqual(self.client.get(en_url, HTTP_HOST="localhost").status_code, 403)
        self.assertEqual(self.client.get(ar_url, HTTP_HOST="localhost").status_code, 403)

        # Admin & Assistant WITHOUT flag -> 403 & no sidebar link
        for actor in (self.admin_without, self.asst_without):
            self.client.force_login(actor)
            over = self.client.get("/en/dashboard/", HTTP_HOST="localhost")
            self.assertEqual(over.status_code, 200)
            self.assertNotContains(over, en_url)
            self.assertEqual(self.client.get(en_url, HTTP_HOST="localhost").status_code, 403)
            self.assertEqual(self.client.get(ar_url, HTTP_HOST="localhost").status_code, 403)

        # Super Admin, Admin WITH flag, Assistant WITH flag -> 200 & sidebar link visible
        for actor in (self.super_user, self.admin_with, self.asst_with):
            self.client.force_login(actor)
            over = self.client.get("/en/dashboard/", HTTP_HOST="localhost")
            self.assertContains(over, en_url)
            self.assertEqual(self.client.get(en_url, HTTP_HOST="localhost").status_code, 200)
            self.assertEqual(self.client.get(ar_url, HTTP_HOST="localhost").status_code, 200)

    def test_reports_default_cairo_today_invalid_params_empty_states_and_bilingual_content(self):
        from datetime import datetime
        from zoneinfo import ZoneInfo
        from django.utils import timezone

        cairo_today = timezone.now().astimezone(ZoneInfo("Africa/Cairo")).date().isoformat()
        self.client.force_login(self.super_user)

        # Default renders today in Africa/Cairo with friendly empty states & clarity notices
        res_en = self.client.get("/en/dashboard/reports/", HTTP_HOST="localhost")
        self.assertEqual(res_en.status_code, 200)
        self.assertEqual(res_en.context["period"].mode, "daily")
        self.assertEqual(res_en.context["period"].date_str, cairo_today)
        self.assertContains(res_en, "by delivery date")
        self.assertContains(res_en, "by order date")
        self.assertContains(res_en, "unaffected by the date filter")
        self.assertContains(res_en, "No product orders in this period")
        self.assertContains(res_en, "No customer or guest orders in this period")
        self.assertContains(res_en, "Low Stock")

        res_ar = self.client.get("/ar/dashboard/reports/", HTTP_HOST="localhost")
        self.assertEqual(res_ar.status_code, 200)
        self.assertContains(res_ar, 'dir="rtl"')
        self.assertContains(res_ar, "حسب تاريخ التسليم")
        self.assertContains(res_ar, "حسب تاريخ إنشاء الطلب")
        self.assertContains(res_ar, "لا يتأثر بفلتر التاريخ")
        self.assertContains(res_ar, "لا توجد مبيعات منتجات في هذه الفترة")
        self.assertContains(res_ar, "مخزون منخفض")

        # Invalid filter query strings must NEVER cause a 500
        for bad_qs in (
            "?mode=bogus&date=not-a-date&month=2026-99&threshold=-5",
            "?mode=daily&date=2026-02-31&threshold=abc",
            "?mode=monthly&month=invalid",
        ):
            r_bad = self.client.get(f"/en/dashboard/reports/{bad_qs}", HTTP_HOST="localhost")
            self.assertEqual(r_bad.status_code, 200, bad_qs)

        # Seed a Delivered order in a specific Cairo month and verify chart data + table rows
        dt_cairo = datetime(2026, 12, 15, 16, 0, 0, tzinfo=ZoneInfo("Africa/Cairo"))
        o = Order.objects.create(
            customer_name="Guest Reports",
            customer_phone="01012345678",
            delivery_address="Nuweiba",
            total_amount=Decimal("120.00"),
            status=Order.Status.DELIVERED,
            delivered_at=dt_cairo,
        )
        Order.objects.filter(pk=o.pk).update(created_at=dt_cairo, delivered_at=dt_cairo)
        OrderItem.objects.create(
            order=o,
            product=self.product,
            product_name_en=self.product.name_en,
            product_name_ar=self.product.name_ar,
            unit_label_en=self.unit.symbol_en,
            unit_label_ar=self.unit.symbol_ar,
            unit_price=Decimal("40.00"),
            quantity=3,
            line_total=Decimal("120.00"),
        )

        res_month_ar = self.client.get(
            "/ar/dashboard/reports/?mode=monthly&month=2026-12", HTTP_HOST="localhost"
        )
        self.assertEqual(res_month_ar.status_code, 200)
        self.assertContains(res_month_ar, "120.00 ج.م")
        self.assertContains(res_month_ar, "ريحان سيناء")
        self.assertContains(res_month_ar, "Guest Reports")
        self.assertContains(res_month_ar, "+201012345678")
        self.assertEqual(res_month_ar.context["top_products_chart_data"]["labels"], ["ريحان سيناء"])
        self.assertEqual(res_month_ar.context["top_products_chart_data"]["orders"], [1])
        self.assertEqual(res_month_ar.context["top_products_chart_data"]["quantities"], [3])

    def test_print_pdf_view_markup_scoping_and_a4_print_css(self):
        self.client.force_login(self.super_user)

        # Other dashboard pages must NOT get the scoped print body class or A4 print styles
        over = self.client.get("/en/dashboard/", HTTP_HOST="localhost")
        self.assertEqual(over.status_code, 200)
        self.assertNotContains(over, "lf-report-print-page")
        self.assertNotContains(over, "size: A4 portrait")

        # Reports page EN & AR have scoped body class, A4 rule, Print button, print header, and chart print img
        from datetime import datetime
        from zoneinfo import ZoneInfo

        dt_cairo = datetime(2026, 12, 16, 15, 0, 0, tzinfo=ZoneInfo("Africa/Cairo"))
        o = Order.objects.create(
            customer_name="Print Buyer",
            customer_phone="01055556666",
            delivery_address="Nuweiba",
            total_amount=Decimal("80.00"),
            status=Order.Status.DELIVERED,
            delivered_at=dt_cairo,
        )
        Order.objects.filter(pk=o.pk).update(created_at=dt_cairo, delivered_at=dt_cairo)
        OrderItem.objects.create(
            order=o,
            product=self.product,
            product_name_en=self.product.name_en,
            product_name_ar=self.product.name_ar,
            unit_label_en=self.unit.symbol_en,
            unit_label_ar=self.unit.symbol_ar,
            unit_price=Decimal("40.00"),
            quantity=2,
            line_total=Decimal("80.00"),
        )

        for lang_prefix, expected_text in (
            ("en", "Print / Save PDF"),
            ("ar", "طباعة / حفظ PDF"),
        ):
            res = self.client.get(
                f"/{lang_prefix}/dashboard/reports/?mode=monthly&month=2026-12",
                HTTP_HOST="localhost",
            )
            self.assertEqual(res.status_code, 200)
            self.assertContains(res, "admin.css?v=")
            self.assertContains(res, "lf-report-print-page")
            self.assertContains(res, "size: A4 portrait;")
            self.assertContains(res, 'id="lfPrintPdfBtn"')
            self.assertContains(res, expected_text)
            self.assertContains(res, "lf-report-print-header")
            self.assertContains(res, 'id="lfTopProductsChartPrintImg"')
            self.assertContains(res, "d-print-none")

        # Verify scoped print rules in admin.css
        from pathlib import Path
        from django.conf import settings

        admin_css = (Path(settings.BASE_DIR) / "static" / "css" / "admin.css").read_text(encoding="utf-8")
        self.assertIn("@media print", admin_css)
        self.assertIn("body.lf-report-print-page::before", admin_css)
        self.assertIn("body.lf-report-print-page .lf-admin-sidebar", admin_css)
        self.assertIn("body.lf-report-print-page .lf-admin-table thead", admin_css)
        self.assertIn("display: table-header-group !important;", admin_css)
        self.assertIn("overflow: visible !important;", admin_css)


class StoreReportsPhaseR3ExcelTests(TestCase):
    def setUp(self):
        User = get_user_model()
        self.super_user = User.objects.create_superuser(
            username="r3_super", email="r3super@example.com", password="StrongPass!123"
        )
        self.super_profile = get_admin_profile(self.super_user)
        self.admin_with = create_team_member(
            actor_profile=self.super_profile,
            username="r3_admin_yes",
            email="r3adminyes@example.com",
            first_name="Admin",
            last_name="Excel",
            password="StrongPass!123",
            role=AdminProfile.Role.ADMIN,
            permissions={"can_view_reports": True},
        ).user
        self.admin_without = create_team_member(
            actor_profile=self.super_profile,
            username="r3_admin_no",
            email="r3adminno@example.com",
            first_name="Admin",
            last_name="NoExcel",
            password="StrongPass!123",
            role=AdminProfile.Role.ADMIN,
            permissions={"can_manage_orders": True, "can_view_reports": False},
        ).user
        self.asst_with = create_team_member(
            actor_profile=self.super_profile,
            username="r3_asst_yes",
            email="r3asstyes@example.com",
            first_name="Asst",
            last_name="Excel",
            password="StrongPass!123",
            role=AdminProfile.Role.ASSISTANT,
            permissions={"can_view_reports": True},
        ).user
        self.asst_without = create_team_member(
            actor_profile=self.super_profile,
            username="r3_asst_no",
            email="r3asstno@example.com",
            first_name="Asst",
            last_name="NoExcel",
            password="StrongPass!123",
            role=AdminProfile.Role.ASSISTANT,
            permissions={"can_manage_products": True, "can_view_reports": False},
        ).user
        self.customer = User.objects.create_user(
            username="r3_cust", email="r3cust@example.com", password="StrongPass!123", is_staff=False
        )

        self.cat = Category.objects.create(name_en="Honey & Herbs", name_ar="عسل وأعشاب")
        self.unit = MeasurementUnit.objects.create(
            name_en="Jar", name_ar="برطمان", symbol_en="jar", symbol_ar="برطمان"
        )
        self.prod_honey = Product.objects.create(
            category=self.cat,
            unit=self.unit,
            sku="SINAI-H01",
            name_en="Sinai Wild Honey",
            name_ar="عسل سيناء البري",
            price=Decimal("250.50"),
            stock_quantity=4,
            is_active=True,
        )
        self.prod_tea = Product.objects.create(
            category=self.cat,
            unit=self.unit,
            sku="SINAI-T02",
            name_en="Mountain Mint",
            name_ar="نعناع جبلي",
            price=Decimal("45.00"),
            stock_quantity=0,
            is_active=False,
        )

    def test_export_rbac_gating(self):
        en_export = "/en/dashboard/reports/export/"
        ar_export = "/ar/dashboard/reports/export/"

        # Anonymous -> redirect
        self.assertEqual(self.client.get(en_export, HTTP_HOST="localhost").status_code, 302)

        # Customer -> 403
        self.client.force_login(self.customer)
        self.assertEqual(self.client.get(en_export, HTTP_HOST="localhost").status_code, 403)
        self.assertEqual(self.client.get(ar_export, HTTP_HOST="localhost").status_code, 403)

        # Staff without can_view_reports -> 403
        for actor in (self.admin_without, self.asst_without):
            self.client.force_login(actor)
            self.assertEqual(self.client.get(en_export, HTTP_HOST="localhost").status_code, 403)
            self.assertEqual(self.client.get(ar_export, HTTP_HOST="localhost").status_code, 403)

        # Staff with can_view_reports -> 200 xlsx
        xlsx_mime = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
        for actor in (self.super_user, self.admin_with, self.asst_with):
            self.client.force_login(actor)
            res = self.client.get(en_export, HTTP_HOST="localhost")
            self.assertEqual(res.status_code, 200)
            self.assertEqual(res["Content-Type"], xlsx_mime)
            self.assertIn(".xlsx", res["Content-Disposition"])

    def test_export_matches_page_totals_formula_safety_and_bilingual_rtl(self):
        import io
        from datetime import datetime
        from zoneinfo import ZoneInfo
        import openpyxl

        cairo = ZoneInfo("Africa/Cairo")
        dt_created = datetime(2026, 12, 10, 14, 0, 0, tzinfo=cairo)
        dt_delivered = datetime(2026, 12, 18, 18, 30, 0, tzinfo=cairo)

        # Delivered order with formula-injection customer name
        o1 = Order.objects.create(
            customer_name="=CMD|' /C calc'!A0",
            customer_phone="01012345678",
            delivery_address="Nuweiba",
            total_amount=Decimal("501.00"),
            status=Order.Status.DELIVERED,
            delivered_at=dt_delivered,
        )
        Order.objects.filter(pk=o1.pk).update(created_at=dt_created, delivered_at=dt_delivered)
        OrderItem.objects.create(
            order=o1,
            product=self.prod_honey,
            product_name_en=self.prod_honey.name_en,
            product_name_ar=self.prod_honey.name_ar,
            unit_label_en=self.unit.symbol_en,
            unit_label_ar=self.unit.symbol_ar,
            unit_price=Decimal("250.50"),
            quantity=2,
            line_total=Decimal("501.00"),
        )

        # Confirmed (not delivered) order in same month from same normalized phone
        o2 = Order.objects.create(
            customer_name="+SUM(1,2)",
            customer_phone="+201012345678",
            delivery_address="Nuweiba",
            total_amount=Decimal("45.00"),
            status=Order.Status.CONFIRMED,
        )
        Order.objects.filter(pk=o2.pk).update(created_at=dt_created)
        OrderItem.objects.create(
            order=o2,
            product=self.prod_tea,
            product_name_en=self.prod_tea.name_en,
            product_name_ar=self.prod_tea.name_ar,
            unit_label_en=self.unit.symbol_en,
            unit_label_ar=self.unit.symbol_ar,
            unit_price=Decimal("45.00"),
            quantity=1,
            line_total=Decimal("45.00"),
        )

        # Cancelled order (excluded from Top Products / Top Customers)
        o3 = Order.objects.create(
            customer_name="Cancelled User",
            customer_phone="01299998888",
            delivery_address="Nuweiba",
            total_amount=Decimal("250.50"),
            status=Order.Status.CANCELLED,
        )
        Order.objects.filter(pk=o3.pk).update(created_at=dt_created)
        OrderItem.objects.create(
            order=o3,
            product=self.prod_honey,
            product_name_en=self.prod_honey.name_en,
            product_name_ar=self.prod_honey.name_ar,
            unit_label_en=self.unit.symbol_en,
            unit_label_ar=self.unit.symbol_ar,
            unit_price=Decimal("250.50"),
            quantity=1,
            line_total=Decimal("250.50"),
        )

        self.client.force_login(self.admin_with)
        qs = "?mode=monthly&month=2026-12&threshold=5"

        # 1. Compare EN HTML page vs EN Export workbook
        res_en_page = self.client.get(f"/en/dashboard/reports/{qs}", HTTP_HOST="localhost")
        self.assertEqual(res_en_page.status_code, 200)
        self.assertContains(res_en_page, "/en/dashboard/reports/export/")

        res_en_xlsx = self.client.get(f"/en/dashboard/reports/export/{qs}", HTTP_HOST="localhost")
        self.assertEqual(res_en_xlsx.status_code, 200)
        wb_en = openpyxl.load_workbook(io.BytesIO(res_en_xlsx.content), data_only=False)

        self.assertEqual(wb_en.sheetnames, ["Summary", "Top Products", "Top Customers", "Stock"])
        for sheet_name in wb_en.sheetnames:
            self.assertFalse(bool(wb_en[sheet_name].views.sheetView[0].rightToLeft))

        page_rep = res_en_page.context["report"]

        # Summary verification (period, plain notes without model field names, numeric KPI cells matching page)
        ws_sum = wb_en["Summary"]
        self.assertIn("December 2026", ws_sum["A2"].value)
        self.assertIn("order date", ws_sum["A3"].value)
        self.assertIn("delivery date", ws_sum["A3"].value)
        self.assertIn("unaffected by the date filter", ws_sum["A3"].value)
        self.assertNotIn("created_at", ws_sum["A3"].value)
        self.assertNotIn("delivered_at", ws_sum["A3"].value)

        self.assertEqual(ws_sum["B6"].data_type, "n")
        self.assertAlmostEqual(float(ws_sum["B6"].value), float(page_rep["summary"]["revenue_total"]), places=2)
        self.assertEqual(ws_sum["B7"].data_type, "n")
        self.assertEqual(ws_sum["B7"].value, page_rep["summary"]["delivered_revenue_count"])
        self.assertEqual(ws_sum["B8"].data_type, "n")
        self.assertEqual(ws_sum["B8"].value, page_rep["summary"]["total_orders"])
        self.assertEqual(ws_sum["B9"].value, page_rep["stock"]["out_of_stock_count"])
        self.assertEqual(ws_sum["B10"].value, page_rep["stock"]["low_stock_count"])

        # Status rows (rows 15..19, NO "Code" column: col 1 = Status label, col 2 = count)
        from apps.core.labels import get_order_status_label

        self.assertEqual(ws_sum.cell(14, 1).value, "Status")
        self.assertEqual(ws_sum.cell(14, 2).value, "Orders Count (by order date)")
        self.assertIsNone(ws_sum.cell(14, 3).value)
        status_cell_map = {ws_sum.cell(r, 1).value: ws_sum.cell(r, 2) for r in range(15, 20)}
        for code, expected_cnt in page_rep["summary"]["status_counts"].items():
            label = get_order_status_label(code, lang="en")
            self.assertEqual(status_cell_map[label].data_type, "n")
            self.assertEqual(status_cell_map[label].value, expected_cnt)

        # Top Products verification (numeric cells, plain notes & snapshot match)
        ws_prod = wb_en["Top Products"]
        self.assertNotIn("created_at", ws_prod["A3"].value)
        self.assertNotIn("delivered_at", ws_prod["A3"].value)
        self.assertEqual(ws_prod["B6"].value, "Sinai Wild Honey")
        self.assertEqual(ws_prod["D6"].data_type, "n")
        self.assertEqual(ws_prod["D6"].value, page_rep["top_products"][0]["order_count"])
        self.assertEqual(ws_prod["E6"].data_type, "n")
        self.assertEqual(ws_prod["E6"].value, page_rep["top_products"][0]["total_quantity"])
        self.assertEqual(ws_prod["F6"].data_type, "n")
        self.assertAlmostEqual(float(ws_prod["F6"].value), float(page_rep["top_products"][0]["total_amount"]), places=2)

        # Top Customers: formula-safe string WITHOUT visible leading apostrophe, phone as text
        ws_cust = wb_en["Top Customers"]
        name_cell = ws_cust["B6"]
        phone_cell = ws_cust["C6"]
        self.assertEqual(name_cell.data_type, "s")
        self.assertEqual(name_cell.value, "+SUM(1,2)")  # latest order display_name (+SUM(1,2))
        self.assertFalse(name_cell.value.startswith("'"))
        self.assertTrue(name_cell.quotePrefix)

        # Also test helper directly with '=...' payload to be explicit about '=' prefix safety
        from apps.dashboard.reports_excel import set_safe_text_cell

        probe_ws = wb_en.create_sheet("Probe")
        c_eq = set_safe_text_cell(probe_ws["A1"], "=CMD|' /C calc'!A0")
        buf_probe = io.BytesIO()
        wb_en.save(buf_probe)
        buf_probe.seek(0)
        wb_reloaded = openpyxl.load_workbook(buf_probe, data_only=False)
        reloaded_eq = wb_reloaded["Probe"]["A1"]
        self.assertEqual(reloaded_eq.data_type, "s")
        self.assertEqual(reloaded_eq.value, "=CMD|' /C calc'!A0")
        self.assertFalse(reloaded_eq.value.startswith("'"))
        self.assertTrue(reloaded_eq.quotePrefix)

        self.assertEqual(phone_cell.data_type, "s")
        self.assertEqual(phone_cell.number_format, "@")
        self.assertEqual(phone_cell.value, "+201012345678")
        self.assertFalse(phone_cell.value.startswith("'"))
        self.assertEqual(ws_cust["E6"].data_type, "n")
        self.assertEqual(ws_cust["E6"].value, page_rep["top_customers"][0]["orders_count"])
        self.assertEqual(ws_cust["F6"].data_type, "n")
        self.assertAlmostEqual(float(ws_cust["F6"].value), float(page_rep["top_customers"][0]["paid_amount"]), places=2)

        # Stock verification: unaffected by date note + numeric price/stock + readable widths
        ws_stk = wb_en["Stock"]
        self.assertIn("unaffected by the date filter", ws_stk["A3"].value)
        self.assertEqual(ws_stk["E6"].data_type, "n")
        self.assertEqual(ws_stk["F6"].data_type, "n")
        for col_letter in ("A", "B", "C", "D", "E", "F", "G", "H"):
            self.assertGreaterEqual(ws_stk.column_dimensions[col_letter].width, 12)

        # 2. Arabic export verification: Arabic sheet names, headers, RTL view & totals parity
        res_ar_page = self.client.get(f"/ar/dashboard/reports/{qs}", HTTP_HOST="localhost")
        res_ar_xlsx = self.client.get(f"/ar/dashboard/reports/export/{qs}", HTTP_HOST="localhost")
        self.assertEqual(res_ar_xlsx.status_code, 200)
        wb_ar = openpyxl.load_workbook(io.BytesIO(res_ar_xlsx.content), data_only=False)

        self.assertEqual(wb_ar.sheetnames, ["الملخص", "أكثر المنتجات", "أكثر العملاء", "المخزون"])
        for sheet_name in wb_ar.sheetnames:
            self.assertTrue(bool(wb_ar[sheet_name].views.sheetView[0].rightToLeft))

        ar_rep = res_ar_page.context["report"]
        ws_ar_sum = wb_ar["الملخص"]
        self.assertNotIn("created_at", ws_ar_sum["A3"].value)
        self.assertNotIn("delivered_at", ws_ar_sum["A3"].value)
        self.assertEqual(ws_ar_sum.cell(14, 1).value, "الحالة")
        self.assertEqual(ws_ar_sum.cell(14, 2).value, "عدد الطلبات (بتاريخ الطلب)")
        self.assertIsNone(ws_ar_sum.cell(14, 3).value)
        self.assertAlmostEqual(
            float(ws_ar_sum["B6"].value),
            float(ar_rep["summary"]["revenue_total"]),
            places=2,
        )
        self.assertNotIn("created_at", wb_ar["أكثر المنتجات"]["A3"].value)
        self.assertEqual(wb_ar["أكثر المنتجات"]["B5"].value, "المنتج")
        self.assertEqual(wb_ar["أكثر المنتجات"]["B6"].value, "عسل سيناء البري")
        self.assertEqual(wb_ar["أكثر العملاء"]["C5"].value, "الهاتف الموحّد")
        self.assertEqual(wb_ar["أكثر العملاء"]["C6"].value, "+201012345678")
        self.assertIn("لا يتأثر بفلتر التاريخ", wb_ar["المخزون"]["A3"].value)

        # 3. Empty period export reopens cleanly with friendly empty-state rows
        res_empty = self.client.get(
            "/en/dashboard/reports/export/?mode=daily&date=2099-01-01", HTTP_HOST="localhost"
        )
        self.assertEqual(res_empty.status_code, 200)
        wb_empty = openpyxl.load_workbook(io.BytesIO(res_empty.content), data_only=False)
        self.assertIn("No product orders", wb_empty["Top Products"]["A6"].value)
        self.assertIn("No customer or guest orders", wb_empty["Top Customers"]["A6"].value)
        self.assertEqual(wb_empty["Summary"]["B6"].value, 0)
