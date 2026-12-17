import re
from urllib.parse import quote

from django.contrib import messages
from django.core.exceptions import PermissionDenied
from django.db.models import Q
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils.http import url_has_allowed_host_and_scheme
from django.utils.translation import get_language
from django.views.decorators.http import require_POST

from apps.core.pagination import paginate_queryset
from apps.dashboard.decorators import module_permission_required, staff_required
from apps.orders.models import Order

from .models import CustomerProfile
from .services import get_customer_metrics_queryset, toggle_customer_active


def _is_arabic():
    return (get_language() or "en").startswith("ar")


def _clean_whatsapp_phone(raw_phone):
    digits = re.sub(r"\D", "", raw_phone or "")
    if digits.startswith("01") and len(digits) == 11:
        digits = f"20{digits[1:]}"
    elif digits.startswith("0") and len(digits) > 1:
        digits = f"2{digits}"
    return digits


@module_permission_required("can_view_customers")
def customer_list(request):
    """
    Dashboard Customers directory with search, status filter, top-customers sorting,
    constant-query annotations, and RBAC enforcement.
    """
    qs = get_customer_metrics_queryset()

    search_query = request.GET.get("q", "").strip()
    status_filter = request.GET.get("status", "all").strip()
    sort_by = request.GET.get("sort", "newest").strip()

    if status_filter == "active":
        qs = qs.filter(user__is_active=True)
    elif status_filter == "disabled":
        qs = qs.filter(user__is_active=False)
    else:
        status_filter = "all"

    if search_query:
        digits_q = re.sub(r"\D", "", search_query)
        phone_q = Q(phone__icontains=search_query)
        if digits_q.startswith("01") and len(digits_q) >= 3:
            phone_q |= Q(phone__icontains=f"+20{digits_q[1:]}")
        elif digits_q:
            phone_q |= Q(phone__icontains=digits_q)

        qs = qs.filter(
            Q(full_name__icontains=search_query)
            | Q(user__first_name__icontains=search_query)
            | Q(user__last_name__icontains=search_query)
            | Q(user__email__icontains=search_query)
            | phone_q
        )

    if sort_by == "most_orders":
        qs = qs.order_by("-orders_count", "-total_spent", "-created_at", "-pk")
    elif sort_by == "top_spent":
        qs = qs.order_by("-total_spent", "-orders_count", "-created_at", "-pk")
    else:
        sort_by = "newest"
        qs = qs.order_by("-created_at", "-pk")

    page_obj, page_range = paginate_queryset(request, qs, per_page=15)

    return render(
        request,
        "dashboard/customers/list.html",
        {
            "customers": page_obj,
            "page_obj": page_obj,
            "page_range": page_range,
            "search_query": search_query,
            "status_filter": status_filter,
            "sort_by": sort_by,
        },
    )


@module_permission_required("can_view_customers")
def customer_detail(request, pk):
    """Customer profile, address, metrics, and order history for authorized staff."""
    profile = get_object_or_404(get_customer_metrics_queryset(), pk=pk)
    orders = Order.objects.filter(customer=profile.user).order_by("-created_at")
    can_manage_orders = request.admin_profile.has_module_permission("can_manage_orders")

    wa_phone = _clean_whatsapp_phone(profile.phone)
    customer_whatsapp_url = f"https://wa.me/{wa_phone}" if wa_phone else ""

    return render(
        request,
        "dashboard/customers/detail.html",
        {
            "customer": profile,
            "orders": orders,
            "can_manage_orders": can_manage_orders,
            "customer_whatsapp_url": customer_whatsapp_url,
        },
    )


@staff_required
@require_POST
def customer_toggle_active(request, pk):
    """Super Admin only: activate or deactivate a non-staff customer account."""
    if not request.admin_profile.is_super_admin:
        raise PermissionDenied("Only Super Admins can change customer account status.")

    target_profile = get_object_or_404(
        CustomerProfile.objects.select_related("user"),
        pk=pk,
        user__is_staff=False,
        user__is_superuser=False,
        user__admin_profile__isnull=True,
    )
    toggle_customer_active(actor_profile=request.admin_profile, target_profile=target_profile)

    is_ar = _is_arabic()
    if target_profile.user.is_active:
        msg = "تم تفعيل حساب العميل بنجاح." if is_ar else "Customer account activated."
    else:
        msg = "تم تعطيل حساب العميل بنجاح." if is_ar else "Customer account deactivated."
    messages.success(request, msg)

    next_url = (request.POST.get("next") or "").strip()
    if next_url and url_has_allowed_host_and_scheme(
        next_url, allowed_hosts={request.get_host()}, require_https=request.is_secure()
    ):
        return redirect(next_url)
    return redirect(reverse("dashboard:customer_detail", args=[target_profile.pk]))
