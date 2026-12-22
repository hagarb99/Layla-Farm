from decimal import Decimal

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from apps.accounts.models import AdminProfile
from apps.accounts.services import create_team_member, get_admin_profile
from apps.catalog.models import Category, MeasurementUnit, Product
from apps.customers.services import register_customer
from apps.orders.cart import SessionCart
from apps.orders.models import Order
from apps.orders.services import OrderDomainError, create_cod_order, update_order_status


class OrderAndStockFlowTests(TestCase):
    def setUp(self):
        self.category = Category.objects.create(name_en="Produce", name_ar="محاصيل")
        self.unit = MeasurementUnit.objects.create(
            name_en="Kilogram", name_ar="كيلو", symbol_en="kg", symbol_ar="كجم"
        )
        self.product = Product.objects.create(
            category=self.category,
            unit=self.unit,
            name_en="Cherry Tomatoes",
            name_ar="طماطم شيري",
            price=Decimal("80.00"),
            stock_quantity=4,
            is_active=True,
        )

    def test_cod_checkout_deducts_stock_and_cancel_restores_stock_once(self):
        self.client.post(
            reverse("orders:cart_add", args=[self.product.pk]),
            {"quantity": 2},
            HTTP_HOST="localhost",
        )
        res = self.client.post(
            reverse("orders:checkout"),
            {
                "customer_name": "Nadia",
                "customer_phone": "01061015541",
                "delivery_address": "Nuweiba, South Sinai",
                "notes": "Morning delivery",
            },
            HTTP_HOST="localhost",
        )
        self.assertEqual(res.status_code, 302)

        self.product.refresh_from_db()
        self.assertEqual(self.product.stock_quantity, 2)

        order = Order.objects.get()
        self.assertEqual(order.payment_method, Order.PaymentMethod.COD)
        self.assertEqual(order.total_amount, Decimal("160.00"))
        self.assertTrue(order.stock_deducted)

        # Cancel order -> restores 2 units back to 4
        update_order_status(order_id=order.pk, new_status=Order.Status.CANCELLED)
        self.product.refresh_from_db()
        order.refresh_from_db()
        self.assertEqual(self.product.stock_quantity, 4)
        self.assertFalse(order.stock_deducted)

        # Repeated cancel must not double-restore stock
        update_order_status(order_id=order.pk, new_status=Order.Status.CANCELLED)
        self.product.refresh_from_db()
        self.assertEqual(self.product.stock_quantity, 4)

    def test_cannot_oversell_when_stock_drops_before_checkout(self):
        request = self.client.request().wsgi_request
        cart = SessionCart(request)
        cart.cart[str(self.product.pk)] = {"quantity": 10}
        cart.save()

        with self.assertRaises(OrderDomainError):
            create_cod_order(
                cart=cart,
                customer_name="Ali",
                customer_phone="01000000000",
                delivery_address="Sinai",
            )
        self.product.refresh_from_db()
        self.assertEqual(self.product.stock_quantity, 4)

    def test_cart_add_blocks_open_redirect_in_next(self):
        # External host or protocol-relative URL must be rejected
        for evil in ("https://evil.example/phish", "//evil.example/steal"):
            res_ok = self.client.post(
                reverse("orders:cart_add", args=[self.product.pk]),
                {"quantity": 1, "next": evil},
                HTTP_HOST="localhost",
            )
            self.assertEqual(res_ok.status_code, 302)
            self.assertEqual(res_ok["Location"], reverse("orders:cart_detail"))

        # Out-of-stock branch also ignores evil next
        self.product.stock_quantity = 0
        self.product.save(update_fields=["stock_quantity"])
        res_oos = self.client.post(
            reverse("orders:cart_add", args=[self.product.pk]),
            {"quantity": 1, "next": "https://evil.example/phish"},
            HTTP_HOST="localhost",
        )
        self.assertEqual(res_oos.status_code, 302)
        self.assertEqual(res_oos["Location"], reverse("catalog:product_list"))

        # Valid same-host relative path is preserved
        self.product.stock_quantity = 5
        self.product.save(update_fields=["stock_quantity"])
        safe_next = reverse("catalog:product_list")
        res_safe = self.client.post(
            reverse("orders:cart_add", args=[self.product.pk]),
            {"quantity": 1, "next": safe_next},
            HTTP_HOST="localhost",
        )
        self.assertEqual(res_safe.status_code, 302)
        self.assertEqual(res_safe["Location"], safe_next)

    def test_order_confirmation_staff_requires_can_manage_orders_or_super_admin(self):
        User = get_user_model()
        super_user = User.objects.create_superuser(
            username="ord_sec_super", email="ordsecsuper@example.com", password="StrongPass!123"
        )
        super_profile = get_admin_profile(super_user)
        staff_no_orders = create_team_member(
            actor_profile=super_profile,
            username="ord_sec_no",
            email="ordsecno@example.com",
            first_name="Staff",
            last_name="NoOrders",
            password="StrongPass!123",
            role=AdminProfile.Role.ADMIN,
            permissions={"can_manage_products": True, "can_manage_orders": False},
        ).user
        staff_with_orders = create_team_member(
            actor_profile=super_profile,
            username="ord_sec_yes",
            email="ordsecyes@example.com",
            first_name="Staff",
            last_name="Orders",
            password="StrongPass!123",
            role=AdminProfile.Role.ASSISTANT,
            permissions={"can_manage_orders": True},
        ).user
        owner = register_customer(
            email="ordsec_owner@example.com",
            password="StrongPass!123",
            full_name="Owner Customer",
            phone="01061015541",
        )
        other_cust = register_customer(
            email="ordsec_other@example.com",
            password="StrongPass!123",
            full_name="Other Customer",
            phone="01099998888",
        )

        # Guest places an order -> sees own confirmation via session["recent_orders"]
        self.client.post(
            reverse("orders:cart_add", args=[self.product.pk]),
            {"quantity": 1},
            HTTP_HOST="localhost",
        )
        guest_checkout = self.client.post(
            reverse("orders:checkout"),
            {
                "customer_name": "Guest Buyer",
                "customer_phone": "01061015541",
                "delivery_address": "Nuweiba",
            },
            HTTP_HOST="localhost",
        )
        self.assertEqual(guest_checkout.status_code, 302)
        guest_conf_url = guest_checkout["Location"]
        self.assertEqual(self.client.get(guest_conf_url, HTTP_HOST="localhost").status_code, 200)

        # Owner order
        owned_order = Order.objects.create(
            customer=owner.user,
            customer_name="Owner Customer",
            customer_phone="+201061015541",
            delivery_address="Nuweiba",
            total_amount=Decimal("80.00"),
        )
        owned_conf_url = reverse("orders:order_confirmation", args=[owned_order.order_number])

        # Owner -> 200, Other customer -> 404
        c_owner = self.client_class(HTTP_HOST="localhost")
        c_owner.force_login(owner.user)
        self.assertEqual(c_owner.get(owned_conf_url).status_code, 200)
        self.assertEqual(c_owner.get(guest_conf_url).status_code, 404)

        c_other = self.client_class(HTTP_HOST="localhost")
        c_other.force_login(other_cust.user)
        self.assertEqual(c_other.get(owned_conf_url).status_code, 404)

        # Staff WITHOUT can_manage_orders -> 404
        c_no = self.client_class(HTTP_HOST="localhost")
        c_no.force_login(staff_no_orders)
        self.assertEqual(c_no.get(owned_conf_url).status_code, 404)
        self.assertEqual(c_no.get(guest_conf_url).status_code, 404)

        # Staff WITH can_manage_orders -> 200, Super Admin -> 200
        c_yes = self.client_class(HTTP_HOST="localhost")
        c_yes.force_login(staff_with_orders)
        self.assertEqual(c_yes.get(owned_conf_url).status_code, 200)
        self.assertEqual(c_yes.get(guest_conf_url).status_code, 200)

        c_sup = self.client_class(HTTP_HOST="localhost")
        c_sup.force_login(super_user)
        self.assertEqual(c_sup.get(owned_conf_url).status_code, 200)
