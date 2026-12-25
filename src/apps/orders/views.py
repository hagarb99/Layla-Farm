from urllib.parse import quote

from django.conf import settings
from django.contrib import messages
from django.http import Http404, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils.http import url_has_allowed_host_and_scheme
from django.utils.translation import get_language
from django.views.decorators.http import require_POST

from apps.accounts.services import get_admin_profile
from apps.catalog.models import Product
from apps.core.labels import get_payment_method_label
from apps.customers.services import format_profile_address, get_customer_profile

from .cart import SessionCart
from .forms import CODCheckoutForm
from .models import Order
from .services import OrderDomainError, create_cod_order


def _is_ajax(request):
    return request.headers.get("X-Requested-With") == "XMLHttpRequest"


def _is_arabic():
    return (get_language() or "en").startswith("ar")


def _safe_next_url(request, default_viewname):
    candidate = (request.POST.get("next") or request.GET.get("next") or "").strip()
    if candidate and url_has_allowed_host_and_scheme(
        candidate,
        allowed_hosts={request.get_host()},
        require_https=request.is_secure(),
    ):
        return candidate
    return default_viewname


def cart_detail(request):
    """Display shopping cart items and subtotal."""
    cart = SessionCart(request)
    items = cart.items()
    has_stock_issue = any(item["exceeds_stock"] for item in items)
    return render(
        request,
        "public/cart.html",
        {
            "cart_items": items,
            "cart_total": cart.total_amount(),
            "has_stock_issue": has_stock_issue,
        },
    )


@require_POST
def cart_add(request, product_id):
    """Add product to cart; supports both standard POST redirect and JSON AJAX response."""
    product = get_object_or_404(Product, pk=product_id, is_active=True, category__is_active=True)
    cart = SessionCart(request)

    try:
        quantity = int(request.POST.get("quantity", 1))
    except (TypeError, ValueError):
        quantity = 1

    added, new_qty = cart.add(product, quantity=quantity)
    is_ar = _is_arabic()

    if not added:
        if product.is_coming_soon:
            msg = (
                "هذا المنتج سيتوفر قريبًا ولا يمكن طلبه حاليًا."
                if is_ar
                else "This product is coming soon and cannot be ordered yet."
            )
        else:
            msg = "هذا المنتج غير متاح حاليًا." if is_ar else "This product is currently out of stock."
        if _is_ajax(request):
            return JsonResponse({"ok": False, "message": msg, "cart_count": cart.total_quantity()}, status=400)
        messages.error(request, msg)
        return redirect(_safe_next_url(request, "catalog:product_list"))

    msg = (
        f"تمت إضافة {product.name_ar} إلى السلة."
        if is_ar
        else f"Added {product.name_en} to your cart."
    )
    if _is_ajax(request):
        return JsonResponse(
            {
                "ok": True,
                "message": msg,
                "quantity": new_qty,
                "cart_count": cart.total_quantity(),
            }
        )

    messages.success(request, msg)
    return redirect(_safe_next_url(request, "orders:cart_detail"))


@require_POST
def cart_update(request, product_id):
    """Update item quantity in cart."""
    product = get_object_or_404(Product, pk=product_id)
    cart = SessionCart(request)
    try:
        quantity = int(request.POST.get("quantity", 1))
    except (TypeError, ValueError):
        quantity = 1
    cart.update(product, quantity)
    return redirect("orders:cart_detail")


@require_POST
def cart_remove(request, product_id):
    """Remove item from cart."""
    cart = SessionCart(request)
    cart.remove(product_id)
    return redirect("orders:cart_detail")


def checkout(request):
    """
    Cash on Delivery checkout view with atomic stock deduction.
    Prefills profile data for logged-in non-staff customers; staff & anonymous users check out as guests.
    """
    cart = SessionCart(request)
    items = cart.items()
    is_ar = _is_arabic()

    if not items:
        messages.warning(
            request,
            "سلة التسوق فارغة. أضف منتجات أولاً." if is_ar else "Your cart is empty. Please add products first.",
        )
        return redirect("catalog:product_list")

    customer_profile = get_customer_profile(getattr(request, "user", None))
    initial_data = None
    if customer_profile and request.method != "POST":
        initial_data = {
            "customer_name": customer_profile.display_name,
            "customer_phone": customer_profile.phone,
            "delivery_address": format_profile_address(customer_profile),
        }

    form = CODCheckoutForm(request.POST or None, initial=initial_data)
    if request.method == "POST" and form.is_valid():
        try:
            order = create_cod_order(
                cart=cart,
                customer_name=form.cleaned_data["customer_name"],
                customer_phone=form.cleaned_data["customer_phone"],
                delivery_address=form.cleaned_data["delivery_address"],
                notes=form.cleaned_data["notes"],
                customer=request.user if customer_profile else None,
            )
            if customer_profile and form.cleaned_data.get("save_to_profile"):
                customer_profile.default_address = form.cleaned_data["delivery_address"].strip()
                customer_profile.save(update_fields=["default_address", "updated_at"])

            recent_orders = list(request.session.get("recent_orders", []))
            if order.order_number not in recent_orders:
                recent_orders.append(order.order_number)
                request.session["recent_orders"] = recent_orders[-20:]
                request.session.modified = True

            return redirect("orders:order_confirmation", order_number=order.order_number)
        except OrderDomainError as exc:
            messages.error(request, str(exc))

    return render(
        request,
        "public/checkout.html",
        {
            "form": form,
            "cart_items": items,
            "cart_total": cart.total_amount(),
        },
    )


def order_confirmation(request, order_number):
    """
    Order confirmation page accessible only to:
    - the session that placed the order (supports guest checkout seamlessly),
    - the owning logged-in customer, or
    - an active Super Admin or staff member with `can_manage_orders`.
    """
    order = get_object_or_404(Order.objects.prefetch_related("items"), order_number=order_number)
    recent_orders = request.session.get("recent_orders", [])
    user = getattr(request, "user", None)
    is_owner = bool(
        user
        and user.is_authenticated
        and not user.is_staff
        and order.customer_id == user.pk
    )
    admin_profile = (
        get_admin_profile(user)
        if (user and user.is_authenticated and user.is_staff and user.is_active)
        else None
    )
    is_authorized_staff = bool(
        admin_profile
        and (
            admin_profile.is_super_admin
            or admin_profile.has_module_permission("can_manage_orders")
        )
    )
    if order.order_number not in recent_orders and not is_owner and not is_authorized_staff:
        raise Http404("Order not found.")

    is_ar = _is_arabic()
    whatsapp_number = getattr(settings, "LAYLA_WHATSAPP_NUMBER", "201061015541")
    payment_label = get_payment_method_label(order.payment_method, lang="ar" if is_ar else "en")

    if is_ar:
        wa_text = (
            f"مرحبًا مزرعة ليلى، قمت بتقديم طلب جديد رقم {order.order_number} "
            f"بقيمة {order.total_amount} ج.م ({payment_label})."
        )
    else:
        wa_text = (
            f"Hello Layla Farm, I placed a {payment_label} order #{order.order_number} "
            f"for {order.total_amount} EGP."
        )

    whatsapp_url = f"https://wa.me/{whatsapp_number}?text={quote(wa_text)}"
    return render(
        request,
        "public/order_confirmation.html",
        {
            "order": order,
            "whatsapp_url": whatsapp_url,
        },
    )
