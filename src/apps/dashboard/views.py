import re
from urllib.parse import quote

from django.contrib import messages
from django.contrib.auth import login, logout
from django.core.exceptions import PermissionDenied, ValidationError
from django.db.models import Q
from django.db.models.deletion import ProtectedError
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils.translation import get_language
from django.views.decorators.http import require_POST

from apps.accounts.models import MODULE_PERMISSION_FIELDS, AdminProfile
from apps.accounts.security import (
    clear_login_failures,
    is_login_rate_limited,
    record_failed_login,
)
from apps.accounts.services import (
    create_team_member,
    toggle_team_member_active,
    update_team_member,
)
from apps.catalog.models import Category, MeasurementUnit, Product
from apps.core.labels import (
    ORDER_STATUS_LABELS,
    get_order_status_choices,
    get_order_status_icon,
    get_order_status_label,
    get_payment_method_label,
    get_staff_role_choices,
)
from apps.core.pagination import paginate_queryset
from apps.orders.models import Order
from apps.orders.services import OrderDomainError, update_order_status

from .decorators import module_permission_required, staff_required, team_manager_required
from .forms import (
    CategoryForm,
    DashboardLoginForm,
    MeasurementUnitForm,
    OrderStatusForm,
    ProductForm,
    TeamMemberCreateForm,
    TeamMemberEditForm,
)
from .reports_excel import build_store_report_workbook, workbook_to_bytes
from .reports_services import build_store_report


def _is_arabic():
    return (get_language() or "en").startswith("ar")


def _clean_whatsapp_phone(raw_phone):
    digits = re.sub(r"\D", "", raw_phone or "")
    if digits.startswith("01") and len(digits) == 11:
        digits = f"20{digits[1:]}"
    elif digits.startswith("0") and len(digits) > 1:
        digits = f"2{digits}"
    return digits


def dashboard_login(request):
    """Staff login page for Layla Farm Admin Dashboard with rate limiting and generic errors."""
    if request.user.is_authenticated and request.user.is_staff:
        return redirect("dashboard:overview")

    is_ar = _is_arabic()
    generic_error = (
        "اسم المستخدم أو كلمة المرور غير صحيحة."
        if is_ar
        else "Invalid username or password."
    )
    lockout_error = (
        "تم تجاوز عدد محاولات الدخول المسموح بها. يرجى المحاولة بعد عدة دقائق."
        if is_ar
        else "Too many sign-in attempts. Please wait a few minutes and try again."
    )

    if request.method == "POST":
        raw_username = (request.POST.get("username") or "").strip()
        form = DashboardLoginForm(request, data=request.POST)
        locked, _ = is_login_rate_limited(request, scope="staff_login", identifier=raw_username)
        if locked:
            form.errors.clear()
            messages.error(request, lockout_error)
            return render(request, "dashboard/login.html", {"form": form}, status=429)

        if form.is_valid():
            user = form.get_user()
            if user.is_staff and user.is_active:
                clear_login_failures(request, scope="staff_login", identifier=raw_username)
                login(request, user)
                return redirect("dashboard:overview")

        # Record failure and show generic error (never leak whether account is non-staff)
        _, just_locked = record_failed_login(
            request, scope="staff_login", identifier=raw_username
        )
        form.errors.clear()
        messages.error(request, lockout_error if just_locked else generic_error)
        return render(
            request,
            "dashboard/login.html",
            {"form": form},
            status=429 if just_locked else 200,
        )

    form = DashboardLoginForm(request)
    return render(request, "dashboard/login.html", {"form": form})


@require_POST
def dashboard_logout(request):
    """Log out administrator and redirect to login."""
    logout(request)
    return redirect("dashboard:login")


@staff_required
def overview(request):
    """Dashboard summary KPIs scoped strictly to modules the logged-in user can access."""
    profile = request.admin_profile
    can_products = profile.has_module_permission("can_manage_products")
    can_categories = profile.has_module_permission("can_manage_categories")
    can_orders = profile.has_module_permission("can_manage_orders")

    context = {
        "can_products": can_products,
        "can_categories": can_categories,
        "can_orders": can_orders,
        "total_products": Product.objects.count() if can_products else 0,
        "in_stock_products": Product.objects.filter(is_active=True, is_coming_soon=False, stock_quantity__gt=0).count() if can_products else 0,
        "out_of_stock_products": Product.objects.filter(is_coming_soon=False, stock_quantity=0).count() if can_products else 0,
        "total_categories": Category.objects.count() if can_categories else 0,
        "total_orders": Order.objects.count() if can_orders else 0,
        "pending_orders": Order.objects.filter(status=Order.Status.PENDING).count() if can_orders else 0,
        "recent_orders": Order.objects.all()[:8] if can_orders else [],
    }
    return render(request, "dashboard/overview.html", context)


@module_permission_required("can_manage_products")
def product_list(request):
    """Admin product catalog view with category pills, status filter, and search."""
    categories = Category.objects.all()
    products = Product.objects.select_related("category", "unit").all()

    category_id = request.GET.get("category", "").strip()
    status_filter = request.GET.get("status", "all").strip()
    search_query = request.GET.get("q", "").strip()

    if category_id.isdigit():
        products = products.filter(category_id=int(category_id))

    if status_filter == "in_stock":
        products = products.filter(is_active=True, is_coming_soon=False, stock_quantity__gt=0)
    elif status_filter == "coming_soon":
        products = products.filter(is_coming_soon=True)
    elif status_filter == "out_of_stock":
        products = products.filter(is_coming_soon=False, stock_quantity=0)
    elif status_filter == "inactive":
        products = products.filter(is_active=False)

    if search_query:
        products = products.filter(
            Q(name_en__icontains=search_query)
            | Q(name_ar__icontains=search_query)
            | Q(sku__icontains=search_query)
        )

    page_obj, page_range = paginate_queryset(request, products, per_page=12)

    return render(
        request,
        "dashboard/products/list.html",
        {
            "categories": categories,
            "products": page_obj,
            "page_obj": page_obj,
            "page_range": page_range,
            "selected_category_id": int(category_id) if category_id.isdigit() else None,
            "status_filter": status_filter,
            "search_query": search_query,
        },
    )


@module_permission_required("can_manage_products")
def product_create(request):
    form = ProductForm(request.POST or None, request.FILES or None)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(
            request,
            "تمت إضافة المنتج بنجاح." if _is_arabic() else "Product created successfully.",
        )
        return redirect("dashboard:product_list")
    return render(request, "dashboard/products/form.html", {"form": form, "is_edit": False})


@module_permission_required("can_manage_products")
def product_edit(request, pk):
    product = get_object_or_404(Product, pk=pk)
    form = ProductForm(request.POST or None, request.FILES or None, instance=product)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(
            request,
            "تم تحديث المنتج بنجاح." if _is_arabic() else "Product updated successfully.",
        )
        return redirect("dashboard:product_list")
    return render(
        request,
        "dashboard/products/form.html",
        {"form": form, "product": product, "is_edit": True},
    )


@module_permission_required("can_manage_products")
@require_POST
def product_delete(request, pk):
    product = get_object_or_404(Product, pk=pk)
    product.delete()
    messages.success(
        request,
        "تم حذف المنتج." if _is_arabic() else "Product deleted.",
    )
    return redirect("dashboard:product_list")


@module_permission_required("can_manage_categories")
def category_list(request):
    categories = Category.objects.all()
    return render(request, "dashboard/categories/list.html", {"categories": categories})


@module_permission_required("can_manage_categories")
def category_create(request):
    form = CategoryForm(request.POST or None, request.FILES or None)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(
            request,
            "تمت إضافة التصنيف بنجاح." if _is_arabic() else "Category created successfully.",
        )
        return redirect("dashboard:category_list")
    return render(request, "dashboard/categories/form.html", {"form": form, "is_edit": False})


@module_permission_required("can_manage_categories")
def category_edit(request, pk):
    category = get_object_or_404(Category, pk=pk)
    form = CategoryForm(request.POST or None, request.FILES or None, instance=category)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(
            request,
            "تم تحديث التصنيف بنجاح." if _is_arabic() else "Category updated successfully.",
        )
        return redirect("dashboard:category_list")
    return render(
        request,
        "dashboard/categories/form.html",
        {"form": form, "category": category, "is_edit": True},
    )


@module_permission_required("can_manage_categories")
@require_POST
def category_delete(request, pk):
    category = get_object_or_404(Category, pk=pk)
    try:
        category.delete()
        messages.success(
            request,
            "تم حذف التصنيف." if _is_arabic() else "Category deleted.",
        )
    except ProtectedError:
        messages.error(
            request,
            "لا يمكن حذف تصنيف مرتبط بمنتجات حالية. يمكنك إلغاء تفعيله بدلًا من الحذف."
            if _is_arabic()
            else "Cannot delete a category that has products. Deactivate it instead.",
        )
    return redirect("dashboard:category_list")


@module_permission_required("can_manage_units")
def unit_list(request):
    units = MeasurementUnit.objects.all()
    return render(request, "dashboard/units/list.html", {"units": units})


@module_permission_required("can_manage_units")
def unit_create(request):
    form = MeasurementUnitForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(
            request,
            "تمت إضافة وحدة القياس بنجاح." if _is_arabic() else "Unit created successfully.",
        )
        return redirect("dashboard:unit_list")
    return render(request, "dashboard/units/form.html", {"form": form, "is_edit": False})


@module_permission_required("can_manage_units")
def unit_edit(request, pk):
    unit = get_object_or_404(MeasurementUnit, pk=pk)
    form = MeasurementUnitForm(request.POST or None, instance=unit)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(
            request,
            "تم تحديث وحدة القياس بنجاح." if _is_arabic() else "Unit updated successfully.",
        )
        return redirect("dashboard:unit_list")
    return render(
        request,
        "dashboard/units/form.html",
        {"form": form, "unit": unit, "is_edit": True},
    )


@module_permission_required("can_manage_units")
@require_POST
def unit_delete(request, pk):
    unit = get_object_or_404(MeasurementUnit, pk=pk)
    try:
        unit.delete()
        messages.success(
            request,
            "تم حذف وحدة القياس." if _is_arabic() else "Unit deleted.",
        )
    except ProtectedError:
        messages.error(
            request,
            "لا يمكن حذف وحدة قياس مستخدمة في منتجات حالية."
            if _is_arabic()
            else "Cannot delete a unit currently assigned to products.",
        )
    return redirect("dashboard:unit_list")


@module_permission_required("can_manage_orders")
def order_list(request):
    orders = Order.objects.all()
    status_filter = request.GET.get("status", "all").strip()
    search_query = request.GET.get("q", "").strip()

    if status_filter != "all":
        orders = orders.filter(status=status_filter)

    if search_query:
        orders = orders.filter(
            Q(order_number__icontains=search_query)
            | Q(customer_name__icontains=search_query)
            | Q(customer_phone__icontains=search_query)
        )

    page_obj, page_range = paginate_queryset(request, orders, per_page=15)

    return render(
        request,
        "dashboard/orders/list.html",
        {
            "orders": page_obj,
            "page_obj": page_obj,
            "page_range": page_range,
            "status_filter": status_filter,
            "search_query": search_query,
            "status_choices": get_order_status_choices(),
        },
    )


@module_permission_required("can_manage_orders")
def order_detail(request, pk):
    order = get_object_or_404(Order.objects.prefetch_related("items"), pk=pk)
    form = OrderStatusForm(
        request.POST or None,
        initial={"status": order.status, "admin_notes": order.admin_notes},
    )

    if request.method == "POST" and form.is_valid():
        try:
            order = update_order_status(
                order_id=order.pk,
                new_status=form.cleaned_data["status"],
                admin_notes=form.cleaned_data["admin_notes"],
            )
            messages.success(
                request,
                "تم تحديث حالة الطلب بنجاح." if _is_arabic() else "Order status updated successfully.",
            )
            return redirect("dashboard:order_detail", pk=order.pk)
        except OrderDomainError as exc:
            messages.error(request, str(exc))

    wa_phone = _clean_whatsapp_phone(order.customer_phone)
    is_ar = _is_arabic()
    lang_code = "ar" if is_ar else "en"
    status_label = get_order_status_label(order.status, lang=lang_code)
    payment_label = get_payment_method_label(order.payment_method, lang=lang_code)
    if is_ar:
        wa_msg = (
            f"مرحبًا {order.customer_name}، نتواصل معك من مزرعة ليلى لتأكيد طلبك "
            f"رقم {order.order_number} ({status_label} · {payment_label}) بقيمة {order.total_amount} ج.م."
        )
    else:
        wa_msg = (
            f"Hello {order.customer_name}, contacting you from Layla Farm to confirm your order "
            f"#{order.order_number} ({status_label} · {payment_label}, {order.total_amount} EGP)."
        )
    customer_whatsapp_url = f"https://wa.me/{wa_phone}?text={quote(wa_msg)}" if wa_phone else ""

    return render(
        request,
        "dashboard/orders/detail.html",
        {
            "order": order,
            "form": form,
            "customer_whatsapp_url": customer_whatsapp_url,
        },
    )


@team_manager_required
def team_list(request):
    """List manageable team members based on 3-tier hierarchy."""
    actor_profile = request.admin_profile
    members = AdminProfile.objects.select_related("user", "created_by").all()

    if actor_profile.is_admin:
        members = members.filter(role=AdminProfile.Role.ASSISTANT)

    role_filter = request.GET.get("role", "all").strip()
    if role_filter in {AdminProfile.Role.SUPER_ADMIN, AdminProfile.Role.ADMIN, AdminProfile.Role.ASSISTANT}:
        members = members.filter(role=role_filter)

    page_obj, page_range = paginate_queryset(request, members, per_page=15)

    return render(
        request,
        "dashboard/team/list.html",
        {
            "members": page_obj,
            "page_obj": page_obj,
            "page_range": page_range,
            "role_filter": role_filter,
            "role_choices": get_staff_role_choices(),
        },
    )


@team_manager_required
def team_create(request):
    """Create a Super Admin, Admin, or Assistant respecting actor's role & permissions."""
    actor_profile = request.admin_profile
    form = TeamMemberCreateForm(request.POST or None, actor_profile=actor_profile)

    if request.method == "POST" and form.is_valid():
        try:
            create_team_member(
                actor_profile=actor_profile,
                username=form.cleaned_data["username"],
                email=form.cleaned_data["email"],
                first_name=form.cleaned_data["first_name"],
                last_name=form.cleaned_data["last_name"],
                password=form.cleaned_data["password"],
                role=form.cleaned_data["role"],
                permissions=form.extracted_permissions(),
                is_active=form.cleaned_data["is_active"],
            )
            messages.success(
                request,
                "تمت إضافة عضو الفريق بنجاح." if _is_arabic() else "Team member created successfully.",
            )
            return redirect("dashboard:team_list")
        except (ValidationError, PermissionDenied) as exc:
            messages.error(request, exc.message if hasattr(exc, "message") else str(exc))

    return render(
        request,
        "dashboard/team/form.html",
        {
            "form": form,
            "is_edit": False,
        },
    )


@team_manager_required
def team_edit(request, pk):
    """Edit an existing team member respecting 3-tier RBAC rules."""
    actor_profile = request.admin_profile
    target_profile = get_object_or_404(AdminProfile.objects.select_related("user"), pk=pk)
    if not actor_profile.can_manage_target(target_profile):
        raise PermissionDenied("You are not allowed to edit this team member.")

    initial_data = {
        "email": target_profile.user.email,
        "first_name": target_profile.user.first_name,
        "last_name": target_profile.user.last_name,
        "role": target_profile.role,
        "is_active": target_profile.user.is_active,
    }
    for field_name in MODULE_PERMISSION_FIELDS:
        initial_data[field_name] = getattr(target_profile, field_name)

    form = TeamMemberEditForm(
        request.POST or None,
        initial=initial_data,
        actor_profile=actor_profile,
        target_user=target_profile.user,
    )

    if request.method == "POST" and form.is_valid():
        try:
            update_team_member(
                actor_profile=actor_profile,
                target_profile=target_profile,
                email=form.cleaned_data["email"],
                first_name=form.cleaned_data["first_name"],
                last_name=form.cleaned_data["last_name"],
                role=form.cleaned_data["role"],
                permissions=form.extracted_permissions(),
                is_active=form.cleaned_data["is_active"],
                new_password=form.cleaned_data.get("new_password", ""),
            )
            messages.success(
                request,
                "تم تحديث بيانات عضو الفريق بنجاح." if _is_arabic() else "Team member updated successfully.",
            )
            return redirect("dashboard:team_list")
        except (ValidationError, PermissionDenied) as exc:
            messages.error(request, exc.message if hasattr(exc, "message") else str(exc))

    return render(
        request,
        "dashboard/team/form.html",
        {
            "form": form,
            "target_profile": target_profile,
            "is_edit": True,
        },
    )


@team_manager_required
@require_POST
def team_toggle_active(request, pk):
    """Activate or deactivate a manageable team member."""
    actor_profile = request.admin_profile
    target_profile = get_object_or_404(AdminProfile.objects.select_related("user"), pk=pk)
    try:
        toggle_team_member_active(actor_profile=actor_profile, target_profile=target_profile)
        messages.success(
            request,
            "تم تحديث حالة الحساب." if _is_arabic() else "Account status updated.",
        )
    except ValidationError as exc:
        messages.error(request, exc.message if hasattr(exc, "message") else str(exc))
    return redirect("dashboard:team_list")


def _build_report_from_request(request):
    """Parse active Store Reports filters from GET query parameters."""
    return build_store_report(
        mode=request.GET.get("mode", "daily").strip().lower(),
        date_str=request.GET.get("date", "").strip(),
        month_str=request.GET.get("month", "").strip(),
        low_stock_threshold=request.GET.get("threshold", "").strip(),
    )


@module_permission_required("can_view_reports")
def store_reports(request):
    """
    Daily and monthly Store Reports (Africa/Cairo) gated by `can_view_reports`:
    - Orders by status & top products/customers (created_at)
    - Delivered revenue & paid amounts (delivered_at)
    - Current stock levels & low-stock alerts
    """
    report = _build_report_from_request(request)
    is_ar = _is_arabic()
    lang_code = "ar" if is_ar else "en"

    status_rows = [
        {
            "code": code,
            "label": get_order_status_label(code, lang=lang_code),
            "icon": get_order_status_icon(code),
            "count": report["summary"]["status_counts"].get(code, 0),
        }
        for code in ORDER_STATUS_LABELS
    ]

    chart_products = report["top_products"][:10]
    top_products_chart_data = {
        "labels": [
            (item["name_ar"] if is_ar else item["name_en"]) or item["name_en"]
            for item in chart_products
        ],
        "orders": [item["order_count"] for item in chart_products],
        "quantities": [item["total_quantity"] for item in chart_products],
        "ordersLabel": "عدد الطلبات" if is_ar else "Orders",
        "quantityLabel": "الكمية" if is_ar else "Quantity",
    }

    return render(
        request,
        "dashboard/reports/index.html",
        {
            "report": report,
            "period": report["period"],
            "status_rows": status_rows,
            "top_products_chart_data": top_products_chart_data,
            "can_view_customers": request.admin_profile.has_module_permission("can_view_customers"),
            "can_manage_products": request.admin_profile.has_module_permission("can_manage_products"),
        },
    )


@module_permission_required("can_view_reports")
def store_reports_export(request):
    """
    Export the active Store Report as a bilingual .xlsx workbook gated by `can_view_reports`.
    Reuses the exact same build_store_report() logic and GET filters as store_reports.
    """
    report = _build_report_from_request(request)
    is_ar = _is_arabic()
    lang_code = "ar" if is_ar else "en"
    period = report["period"]
    period_slug = period.month_str if period.mode == "monthly" else period.date_str
    filename = f"layla-farm-report-{period.mode}-{period_slug}-{lang_code}.xlsx"

    wb = build_store_report_workbook(report, is_ar=is_ar)
    content = workbook_to_bytes(wb)
    response = HttpResponse(
        content,
        content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    )
    response["Content-Disposition"] = f'attachment; filename="{filename}"'
    return response
