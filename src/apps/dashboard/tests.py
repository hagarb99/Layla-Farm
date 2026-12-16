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
