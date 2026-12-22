from decimal import Decimal
import uuid

from django.conf import settings
from django.core.validators import MinValueValidator
from django.db import models
from django.utils import timezone

from apps.catalog.models import Product


def generate_order_number():
    """Generate a readable unique order reference such as LF-20261213-A1B2."""
    date_part = timezone.localdate().strftime("%Y%m%d")
    random_part = uuid.uuid4().hex[:4].upper()
    return f"LF-{date_part}-{random_part}"


class Order(models.Model):
    """Customer order record (Cash on Delivery in Phase 1; extensible for future card payments)."""

    class PaymentMethod(models.TextChoices):
        COD = "cod", "Cash on Delivery"

    class Status(models.TextChoices):
        PENDING = "pending", "Pending Confirmation"
        CONFIRMED = "confirmed", "Confirmed"
        OUT_FOR_DELIVERY = "out_for_delivery", "Out for Delivery"
        DELIVERED = "delivered", "Delivered"
        CANCELLED = "cancelled", "Cancelled"

    order_number = models.CharField(
        max_length=30,
        unique=True,
        default=generate_order_number,
        editable=False,
    )
    customer = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="orders",
    )
    customer_name = models.CharField(max_length=150)
    customer_phone = models.CharField(max_length=30)
    delivery_address = models.TextField()
    notes = models.TextField(blank=True)

    payment_method = models.CharField(
        max_length=20,
        choices=PaymentMethod.choices,
        default=PaymentMethod.COD,
    )
    status = models.CharField(
        max_length=25,
        choices=Status.choices,
        default=Status.PENDING,
    )
    total_amount = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        default=Decimal("0.00"),
    )
    stock_deducted = models.BooleanField(default=True)
    admin_notes = models.TextField(blank=True)
    delivered_at = models.DateTimeField(null=True, blank=True)

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]

    def save(self, *args, **kwargs):
        """
        Stamp `delivered_at` strictly on transition into Delivered; preserve it on later saves
        while remaining Delivered; clear it whenever leaving Delivered.
        """
        update_fields = kwargs.get("update_fields")
        delivered_changed = False

        if self.pk is None:
            if self.status == self.Status.DELIVERED:
                if self.delivered_at is None:
                    self.delivered_at = timezone.now()
                    delivered_changed = True
            else:
                if self.delivered_at is not None:
                    self.delivered_at = None
                    delivered_changed = True
        else:
            prev_status = (
                Order.objects.filter(pk=self.pk).values_list("status", flat=True).first()
            )
            if prev_status is None:
                if self.status == self.Status.DELIVERED and self.delivered_at is None:
                    self.delivered_at = timezone.now()
                    delivered_changed = True
                elif self.status != self.Status.DELIVERED and self.delivered_at is not None:
                    self.delivered_at = None
                    delivered_changed = True
            elif prev_status != self.Status.DELIVERED and self.status == self.Status.DELIVERED:
                self.delivered_at = timezone.now()
                delivered_changed = True
            elif self.status != self.Status.DELIVERED and self.delivered_at is not None:
                self.delivered_at = None
                delivered_changed = True

        if update_fields is not None and delivered_changed:
            fields_set = set(update_fields)
            fields_set.add("delivered_at")
            kwargs["update_fields"] = list(fields_set)

        super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.order_number} - {self.customer_name} ({self.get_status_display()})"


class OrderItem(models.Model):
    """Snapshot of a purchased product line inside an Order."""

    order = models.ForeignKey(
        Order,
        on_delete=models.CASCADE,
        related_name="items",
    )
    product = models.ForeignKey(
        Product,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="order_items",
    )
    product_name_en = models.CharField(max_length=160)
    product_name_ar = models.CharField(max_length=160)
    unit_label_en = models.CharField(max_length=30)
    unit_label_ar = models.CharField(max_length=30)
    unit_price = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        validators=[MinValueValidator(Decimal("0.01"))],
    )
    quantity = models.PositiveIntegerField(validators=[MinValueValidator(1)])
    line_total = models.DecimalField(max_digits=12, decimal_places=2)

    def __str__(self):
        return f"{self.product_name_en} x {self.quantity}"
