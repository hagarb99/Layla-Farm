from decimal import Decimal

from django.test import TestCase
from django.urls import reverse

from apps.catalog.models import Category, MeasurementUnit, Product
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
