from dataclasses import dataclass
from datetime import date, datetime, timedelta
from decimal import Decimal
import re
from zoneinfo import ZoneInfo

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db.models import Count, Sum
from django.db.models.functions import Coalesce
from django.utils import timezone

from apps.catalog.models import Product
from apps.customers.services import normalize_egyptian_phone
from apps.orders.models import Order, OrderItem

CAIRO_TZ = ZoneInfo("Africa/Cairo")

_AR_MONTHS = (
    "",
    "يناير",
    "فبراير",
    "مارس",
    "أبريل",
    "مايو",
    "يونيو",
    "يوليو",
    "أغسطس",
    "سبتمبر",
    "أكتوبر",
    "نوفمبر",
    "ديسمبر",
)


@dataclass(frozen=True)
class ReportPeriod:
    mode: str
    start_dt: datetime
    end_dt: datetime
    date_str: str
    month_str: str
    label_en: str
    label_ar: str


def get_low_stock_threshold(raw_threshold=None):
    """Resolve configurable low-stock threshold (global default or non-negative filter override)."""
    default_val = max(0, int(getattr(settings, "LOW_STOCK_THRESHOLD", 5)))
    if raw_threshold in (None, ""):
        return default_val
    try:
        parsed = int(raw_threshold)
        return parsed if parsed >= 0 else default_val
    except (TypeError, ValueError):
        return default_val


def normalize_report_phone(raw_phone):
    """
    Normalize order phone into canonical +20... format so guest and registered orders
    with `010...` / `+2010...` / spaces group together cleanly.
    """
    cleaned = (raw_phone or "").strip()
    if not cleaned:
        return "unknown"
    try:
        return normalize_egyptian_phone(cleaned)
    except ValidationError:
        digits = re.sub(r"\D", "", cleaned)
        return digits or cleaned


def resolve_report_period(mode="daily", date_str=None, month_str=None, *, now=None):
    """
    Resolve an Africa/Cairo half-open window [start_dt, end_dt) for daily or monthly reports.
    Falls back cleanly to today's Cairo date / month if inputs are missing or invalid.
    """
    mode = "monthly" if mode == "monthly" else "daily"
    current_cairo = (now or timezone.now()).astimezone(CAIRO_TZ).date()

    if mode == "monthly":
        year, month = current_cairo.year, current_cairo.month
        if month_str:
            m = re.match(r"^(\d{4})-(\d{2})$", str(month_str).strip())
            if m:
                y_cand, m_cand = int(m.group(1)), int(m.group(2))
                if 1 <= m_cand <= 12 and 2000 <= y_cand <= 2100:
                    year, month = y_cand, m_cand

        start_dt = datetime(year, month, 1, 0, 0, 0, tzinfo=CAIRO_TZ)
        if month == 12:
            end_dt = datetime(year + 1, 1, 1, 0, 0, 0, tzinfo=CAIRO_TZ)
        else:
            end_dt = datetime(year, month + 1, 1, 0, 0, 0, tzinfo=CAIRO_TZ)

        m_str = f"{year:04d}-{month:02d}"
        d_str = current_cairo.isoformat()
        return ReportPeriod(
            mode="monthly",
            start_dt=start_dt,
            end_dt=end_dt,
            date_str=d_str,
            month_str=m_str,
            label_en=start_dt.strftime("%B %Y"),
            label_ar=f"{_AR_MONTHS[month]} {year}",
        )

    target_date = current_cairo
    if date_str:
        try:
            target_date = date.fromisoformat(str(date_str).strip())
        except ValueError:
            target_date = current_cairo

    start_dt = datetime(
        target_date.year, target_date.month, target_date.day, 0, 0, 0, tzinfo=CAIRO_TZ
    )
    end_dt = start_dt + timedelta(days=1)
    return ReportPeriod(
        mode="daily",
        start_dt=start_dt,
        end_dt=end_dt,
        date_str=target_date.isoformat(),
        month_str=f"{target_date.year:04d}-{target_date.month:02d}",
        label_en=target_date.isoformat(),
        label_ar=target_date.isoformat(),
    )


def build_store_report(*, mode="daily", date_str=None, month_str=None, low_stock_threshold=None, now=None):
    """
    Build all Store Reports datasets in Africa/Cairo timezone:
    - Summary cards: status counts (created_at) and revenue (Delivered + delivered_at)
    - Top products: ranked by order count (created_at, excluding Cancelled), with qty and amount
    - Top customers: ranked by order count (created_at, excluding Cancelled), including guests
      grouped by normalized phone, with paid amount summed from Delivered orders (delivered_at)
    - Stock levels and low-stock alerts (current catalog snapshot)
    """
    period = resolve_report_period(mode=mode, date_str=date_str, month_str=month_str, now=now)
    threshold = get_low_stock_threshold(low_stock_threshold)
    start_dt, end_dt = period.start_dt, period.end_dt

    # 1. Orders by status (created_at window)
    status_counts = {code: 0 for code, _ in Order.Status.choices}
    grouped_statuses = (
        Order.objects.filter(created_at__gte=start_dt, created_at__lt=end_dt)
        .values("status")
        .annotate(total=Count("id"))
    )
    total_orders = 0
    for row in grouped_statuses:
        code = row["status"]
        cnt = int(row["total"] or 0)
        if code in status_counts:
            status_counts[code] = cnt
        total_orders += cnt

    # 2. Revenue & Delivered paid amounts by normalized phone (delivered_at window, Delivered only)
    delivered_in_window = (
        Order.objects.filter(
            status=Order.Status.DELIVERED,
            delivered_at__isnull=False,
            delivered_at__gte=start_dt,
            delivered_at__lt=end_dt,
        )
        .only("id", "customer_phone", "total_amount")
    )
    revenue_total = Decimal("0.00")
    delivered_revenue_count = 0
    paid_by_phone = {}
    for order in delivered_in_window:
        amt = order.total_amount or Decimal("0.00")
        revenue_total += amt
        delivered_revenue_count += 1
        norm_phone = normalize_report_phone(order.customer_phone)
        paid_by_phone[norm_phone] = paid_by_phone.get(norm_phone, Decimal("0.00")) + amt

    # 3. Top Products (created_at window, excluding Cancelled; ranked by number of orders)
    top_products_qs = (
        OrderItem.objects.filter(
            order__created_at__gte=start_dt,
            order__created_at__lt=end_dt,
        )
        .exclude(order__status=Order.Status.CANCELLED)
        .values("product_id", "product_name_en", "product_name_ar", "unit_label_en", "unit_label_ar")
        .annotate(
            order_count=Count("order_id", distinct=True),
            total_quantity=Coalesce(Sum("quantity"), 0),
            total_amount=Coalesce(Sum("line_total"), Decimal("0.00")),
        )
        .order_by("-order_count", "-total_quantity", "-total_amount", "product_name_en")
    )
    top_products = [
        {
            "product_id": row["product_id"],
            "name_en": row["product_name_en"],
            "name_ar": row["product_name_ar"],
            "unit_en": row["unit_label_en"],
            "unit_ar": row["unit_label_ar"],
            "order_count": int(row["order_count"] or 0),
            "total_quantity": int(row["total_quantity"] or 0),
            "total_amount": row["total_amount"] or Decimal("0.00"),
        }
        for row in top_products_qs
    ]

    # 4. Top Customers (created_at window, excluding Cancelled, including guests by normalized phone)
    customer_orders = (
        Order.objects.filter(created_at__gte=start_dt, created_at__lt=end_dt)
        .exclude(status=Order.Status.CANCELLED)
        .select_related("customer", "customer__customer_profile")
        .order_by("-created_at", "-id")
    )
    customer_buckets = {}
    for order in customer_orders:
        norm_phone = normalize_report_phone(order.customer_phone)
        bucket = customer_buckets.get(norm_phone)
        display_name = (order.customer_name or "").strip()
        is_registered = bool(
            order.customer_id
            and order.customer
            and not order.customer.is_staff
            and not order.customer.is_superuser
        )
        profile_id = None
        if is_registered and hasattr(order.customer, "customer_profile"):
            profile_id = order.customer.customer_profile.pk
            full_name = order.customer.get_full_name().strip()
            if full_name:
                display_name = full_name

        if bucket is None:
            customer_buckets[norm_phone] = {
                "normalized_phone": norm_phone,
                "display_name": display_name or norm_phone,
                "orders_count": 1,
                "paid_amount": paid_by_phone.get(norm_phone, Decimal("0.00")),
                "is_registered": is_registered,
                "customer_profile_id": profile_id,
                "last_order_at": order.created_at,
            }
        else:
            bucket["orders_count"] += 1
            if is_registered and not bucket["is_registered"]:
                bucket["is_registered"] = True
                bucket["customer_profile_id"] = profile_id
                if display_name:
                    bucket["display_name"] = display_name

    top_customers = sorted(
        customer_buckets.values(),
        key=lambda row: (-row["orders_count"], -row["paid_amount"], row["normalized_phone"]),
    )

    # 5. Stock levels & low-stock alerts (current catalog snapshot)
    stock_products = Product.objects.select_related("category", "unit").order_by(
        "stock_quantity", "name_en"
    )
    stock_rows = []
    out_of_stock_rows = []
    low_stock_rows = []
    healthy_stock_count = 0

    for prod in stock_products:
        if prod.stock_quantity == 0:
            alert_level = "out_of_stock"
        elif prod.stock_quantity <= threshold:
            alert_level = "low_stock"
        else:
            alert_level = "in_stock"

        row = {
            "id": prod.pk,
            "sku": prod.sku,
            "name_en": prod.name_en,
            "name_ar": prod.name_ar,
            "category_en": prod.category.name_en,
            "category_ar": prod.category.name_ar,
            "unit_en": prod.unit.symbol_en,
            "unit_ar": prod.unit.symbol_ar,
            "price": prod.price,
            "stock_quantity": prod.stock_quantity,
            "is_active": prod.is_active,
            "alert_level": alert_level,
        }
        stock_rows.append(row)
        if alert_level == "out_of_stock":
            out_of_stock_rows.append(row)
        elif alert_level == "low_stock":
            low_stock_rows.append(row)
        else:
            healthy_stock_count += 1

    return {
        "period": period,
        "low_stock_threshold": threshold,
        "summary": {
            "total_orders": total_orders,
            "status_counts": status_counts,
            "revenue_total": revenue_total,
            "delivered_revenue_count": delivered_revenue_count,
        },
        "top_products": top_products,
        "top_customers": top_customers,
        "stock": {
            "all_products": stock_rows,
            "out_of_stock": out_of_stock_rows,
            "low_stock": low_stock_rows,
            "alert_items": out_of_stock_rows + low_stock_rows,
            "total_products": len(stock_rows),
            "out_of_stock_count": len(out_of_stock_rows),
            "low_stock_count": len(low_stock_rows),
            "healthy_stock_count": healthy_stock_count,
        },
    }
