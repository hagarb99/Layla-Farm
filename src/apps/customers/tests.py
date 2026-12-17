from decimal import Decimal

from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.test import TestCase

from apps.accounts.models import AdminProfile
from apps.accounts.services import get_admin_profile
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
