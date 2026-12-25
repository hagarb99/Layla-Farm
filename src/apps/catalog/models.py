from decimal import Decimal
import uuid

from django.core.validators import MinValueValidator
from django.db import models
from django.utils.text import slugify


def generate_unique_slug(model_cls, source_text, instance_pk=None):
    """Create a unique URL slug from English or fallback text."""
    base_slug = slugify(source_text) or f"item-{uuid.uuid4().hex[:8]}"
    candidate = base_slug
    counter = 1
    qs = model_cls.objects.all()
    if instance_pk:
        qs = qs.exclude(pk=instance_pk)
    while qs.filter(slug=candidate).exists():
        candidate = f"{base_slug}-{counter}"
        counter += 1
    return candidate


class Category(models.Model):
    """Product category with bilingual names and ordering."""

    name_en = models.CharField(max_length=120)
    name_ar = models.CharField(max_length=120)
    slug = models.SlugField(max_length=140, unique=True, blank=True)
    image = models.ImageField(upload_to="categories/", blank=True, null=True)
    display_order = models.PositiveIntegerField(default=0)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["display_order", "name_en"]
        verbose_name_plural = "Categories"

    def save(self, *args, **kwargs):
        if not self.slug:
            self.slug = generate_unique_slug(Category, self.name_en or self.name_ar, self.pk)
        super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.name_en} / {self.name_ar}"


class MeasurementUnit(models.Model):
    """Administrator-defined unit of measurement for products (e.g., kg, bunch, box)."""

    name_en = models.CharField(max_length=80)
    name_ar = models.CharField(max_length=80)
    symbol_en = models.CharField(max_length=20)
    symbol_ar = models.CharField(max_length=20)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["name_en"]

    def __str__(self):
        return f"{self.name_en} ({self.symbol_en})"


class Product(models.Model):
    """Organic farm crop or product with stock-driven availability."""

    category = models.ForeignKey(
        Category,
        on_delete=models.PROTECT,
        related_name="products",
    )
    unit = models.ForeignKey(
        MeasurementUnit,
        on_delete=models.PROTECT,
        related_name="products",
    )
    sku = models.CharField(max_length=50, blank=True)
    name_en = models.CharField(max_length=160)
    name_ar = models.CharField(max_length=160)
    slug = models.SlugField(max_length=180, unique=True, blank=True)
    description_en = models.TextField(blank=True)
    description_ar = models.TextField(blank=True)
    price = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        validators=[MinValueValidator(Decimal("0.01"))],
    )
    stock_quantity = models.PositiveIntegerField(default=0)
    image = models.ImageField(upload_to="products/", blank=True, null=True)
    is_active = models.BooleanField(default=True)
    is_coming_soon = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at", "name_en"]

    @property
    def is_available(self):
        """Return True only when product is active, not coming soon, and has positive stock."""
        return self.is_active and not self.is_coming_soon and self.stock_quantity > 0

    def save(self, *args, **kwargs):
        if not self.slug:
            self.slug = generate_unique_slug(Product, self.name_en or self.name_ar, self.pk)
        super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.name_en} ({self.stock_quantity} {self.unit.symbol_en})"
