from urllib.parse import quote

from django.conf import settings
from django.contrib import messages
from django.contrib.auth import logout, update_session_auth_hash
from django.contrib.auth.views import (
    PasswordResetCompleteView,
    PasswordResetConfirmView,
    PasswordResetDoneView,
    PasswordResetView,
)
from django.core.exceptions import ValidationError
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse, reverse_lazy
from django.utils.http import url_has_allowed_host_and_scheme
from django.utils.translation import get_language
from django.views.decorators.http import require_POST

from apps.accounts.security import (
    clear_login_failures,
    consume_action_rate_limit,
    is_login_rate_limited,
    login_preserving_cart,
    record_failed_login,
)
from apps.core.labels import get_order_status_label, get_payment_method_label
from apps.core.pagination import paginate_queryset
from apps.orders.models import Order

from .decorators import customer_required
from .forms import (
    CustomerLoginForm,
    CustomerPasswordChangeForm,
    CustomerPasswordResetForm,
    CustomerProfileForm,
    CustomerRegisterForm,
    CustomerSetPasswordForm,
)
from .services import (
    authenticate_customer,
    get_customer_profile,
    register_customer,
    update_customer_profile,
)


def _is_arabic():
    return (get_language() or "en").startswith("ar")


def _safe_next_url(request, default_urlname="customers:account_home"):
    candidate = (request.POST.get("next") or request.GET.get("next") or "").strip()
    if candidate and url_has_allowed_host_and_scheme(
        candidate,
        allowed_hosts={request.get_host()},
        require_https=request.is_secure(),
    ):
        return candidate
    return reverse(default_urlname)


def customer_register(request):
    """Register a new storefront customer account (staff remain strictly separate)."""
    if get_customer_profile(request.user):
        return redirect("customers:account_home")

    is_ar = _is_arabic()
    next_url = request.POST.get("next") or request.GET.get("next") or ""
    form = CustomerRegisterForm(request.POST or None)

    if request.method == "POST":
        throttled, _ = consume_action_rate_limit(
            request,
            scope="customer_register",
            max_attempts=getattr(settings, "AUTH_REGISTER_RATE_LIMIT_MAX_ATTEMPTS", 10),
            window=getattr(settings, "AUTH_RATE_LIMIT_WINDOW_SECONDS", 900),
        )
        if throttled:
            form.add_error(
                None,
                "تم تجاوز عدد المحاولات المسموح بها. يرجى المحاولة بعد عدة دقائق."
                if is_ar
                else "Too many attempts. Please wait a few minutes and try again.",
            )
            return render(
                request,
                "customers/register.html",
                {"form": form, "next_url": next_url},
                status=429,
            )

    if request.method == "POST" and form.is_valid():
        try:
            profile = register_customer(
                email=form.cleaned_data["email"],
                password=form.cleaned_data["password1"],
                full_name=form.cleaned_data["full_name"],
                phone=form.cleaned_data["phone"],
            )
            login_preserving_cart(request, profile.user)
            messages.success(
                request,
                "مرحبًا بك في مزرعة ليلى! تم إنشاء حسابك بنجاح."
                if is_ar
                else "Welcome to Layla Farm! Your account has been created.",
            )
            return redirect(_safe_next_url(request))
        except ValidationError as exc:
            form.add_error(None, exc.message if hasattr(exc, "message") else str(exc))

    return render(
        request,
        "customers/register.html",
        {"form": form, "next_url": next_url},
    )


def customer_login(request):
    """
    Customer email + password sign-in with per-(IP + email) rate limiting,
    generic failure errors, open-redirect protection, and cart preservation across login.
    """
    if get_customer_profile(request.user):
        return redirect(_safe_next_url(request))

    is_ar = _is_arabic()
    next_url = request.POST.get("next") or request.GET.get("next") or ""
    generic_error = (
        "البريد الإلكتروني أو كلمة المرور غير صحيحة."
        if is_ar
        else "Invalid email or password."
    )
    lockout_error = (
        "تم تجاوز عدد محاولات الدخول المسموح بها. يرجى المحاولة بعد عدة دقائق."
        if is_ar
        else "Too many sign-in attempts. Please wait a few minutes and try again."
    )

    if request.method == "POST":
        raw_email = (request.POST.get("email") or "").strip().lower()
        form = CustomerLoginForm(request.POST)
        locked, _ = is_login_rate_limited(
            request, scope="customer_login", identifier=raw_email
        )
        if locked:
            form.add_error(None, lockout_error)
            return render(
                request,
                "customers/login.html",
                {"form": form, "next_url": next_url},
                status=429,
            )

        if form.is_valid():
            user = authenticate_customer(
                request,
                email=form.cleaned_data["email"],
                password=form.cleaned_data["password"],
            )
            if user is not None:
                clear_login_failures(request, scope="customer_login", identifier=raw_email)
                login_preserving_cart(request, user)
                messages.success(
                    request,
                    "تم تسجيل الدخول بنجاح." if is_ar else "Signed in successfully.",
                )
                return redirect(_safe_next_url(request))

        _, just_locked = record_failed_login(
            request, scope="customer_login", identifier=raw_email
        )
        form.add_error(None, lockout_error if just_locked else generic_error)
        return render(
            request,
            "customers/login.html",
            {"form": form, "next_url": next_url},
            status=429 if just_locked else 200,
        )

    form = CustomerLoginForm()
    return render(
        request,
        "customers/login.html",
        {"form": form, "next_url": next_url},
    )


@require_POST
def customer_logout(request):
    """Log out user and flush session (clears session cart per standard Django flush)."""
    logout(request)
    messages.info(
        request,
        "تم تسجيل الخروج بنجاح." if _is_arabic() else "You have been signed out.",
    )
    return redirect("core:home")


class CustomerPasswordResetView(PasswordResetView):
    form_class = CustomerPasswordResetForm
    template_name = "customers/password_reset_form.html"
    email_template_name = "customers/emails/password_reset_email.txt"
    subject_template_name = "customers/emails/password_reset_subject.txt"
    success_url = reverse_lazy("customers:password_reset_done")

    def post(self, request, *args, **kwargs):
        throttled, _ = consume_action_rate_limit(
            request,
            scope="customer_password_reset",
            max_attempts=getattr(settings, "AUTH_PASSWORD_RESET_RATE_LIMIT_MAX_ATTEMPTS", 5),
            window=getattr(settings, "AUTH_RATE_LIMIT_WINDOW_SECONDS", 900),
        )
        if throttled:
            form = self.get_form()
            form.add_error(
                None,
                "تم تجاوز عدد المحاولات المسموح بها. يرجى المحاولة بعد عدة دقائق."
                if _is_arabic()
                else "Too many attempts. Please wait a few minutes and try again.",
            )
            return self.render_to_response(self.get_context_data(form=form), status=429)
        return super().post(request, *args, **kwargs)

    def form_valid(self, form):
        self.extra_email_context = {"IS_AR": _is_arabic()}
        return super().form_valid(form)


class CustomerPasswordResetDoneView(PasswordResetDoneView):
    template_name = "customers/password_reset_done.html"


class CustomerPasswordResetConfirmView(PasswordResetConfirmView):
    form_class = CustomerSetPasswordForm
    template_name = "customers/password_reset_confirm.html"
    success_url = reverse_lazy("customers:password_reset_complete")

    def get_user(self, uidb64):
        user = super().get_user(uidb64)
        if not user or user.is_staff or user.is_superuser or not hasattr(user, "customer_profile"):
            return None
        return user


class CustomerPasswordResetCompleteView(PasswordResetCompleteView):
    template_name = "customers/password_reset_complete.html"


@customer_required
def account_home(request):
    """Customer account overview with greeting, latest orders, quick links, and saved address."""
    latest_orders = (
        Order.objects.filter(customer=request.user)
        .prefetch_related("items")
        .order_by("-created_at")[:5]
    )
    total_orders = Order.objects.filter(customer=request.user).count()
    return render(
        request,
        "customers/account_home.html",
        {
            "customer_profile": request.customer_profile,
            "latest_orders": latest_orders,
            "total_orders": total_orders,
        },
    )


@customer_required
def account_profile(request):
    """Edit customer profile / saved address and change password (keeping session logged in)."""
    profile = request.customer_profile
    is_ar = _is_arabic()
    profile_initial = {
        "full_name": request.user.get_full_name().strip(),
        "phone": profile.phone,
        "city_area": profile.city_area,
        "default_address": profile.default_address,
        "marketing_opt_in": profile.marketing_opt_in,
    }

    profile_form = CustomerProfileForm(initial=profile_initial, prefix="profile")
    password_form = CustomerPasswordChangeForm(request.user, prefix="pw")

    if request.method == "POST":
        action = request.POST.get("form_action")
        if action == "password":
            password_form = CustomerPasswordChangeForm(
                request.user, data=request.POST, prefix="pw"
            )
            if password_form.is_valid():
                user = password_form.save()
                update_session_auth_hash(request, user)
                messages.success(
                    request,
                    "تم تغيير كلمة المرور بنجاح."
                    if is_ar
                    else "Your password has been updated.",
                )
                return redirect("customers:profile")
        else:
            profile_form = CustomerProfileForm(request.POST, prefix="profile")
            if profile_form.is_valid():
                try:
                    update_customer_profile(
                        profile,
                        full_name=profile_form.cleaned_data["full_name"],
                        phone=profile_form.cleaned_data["phone"],
                        city_area=profile_form.cleaned_data["city_area"],
                        default_address=profile_form.cleaned_data["default_address"],
                        marketing_opt_in=profile_form.cleaned_data["marketing_opt_in"],
                    )
                    messages.success(
                        request,
                        "تم حفظ بيانات الحساب بنجاح."
                        if is_ar
                        else "Your profile has been saved.",
                    )
                    return redirect("customers:profile")
                except ValidationError as exc:
                    profile_form.add_error(
                        None, exc.message if hasattr(exc, "message") else str(exc)
                    )

    return render(
        request,
        "customers/profile.html",
        {
            "customer_profile": profile,
            "profile_form": profile_form,
            "password_form": password_form,
        },
    )


@customer_required
def account_orders(request):
    """Paginated list of orders belonging strictly to the logged-in customer."""
    orders_qs = (
        Order.objects.filter(customer=request.user)
        .prefetch_related("items")
        .order_by("-created_at")
    )
    page_obj, page_range = paginate_queryset(request, orders_qs, per_page=10)
    return render(
        request,
        "customers/orders_list.html",
        {
            "orders": page_obj,
            "page_obj": page_obj,
            "page_range": page_range,
        },
    )


@customer_required
def account_order_detail(request, order_number):
    """Order detail restricted strictly to `customer=request.user` (returns 404 otherwise)."""
    order = get_object_or_404(
        Order.objects.prefetch_related("items"),
        order_number=order_number,
        customer=request.user,
    )
    is_ar = _is_arabic()
    lang_code = "ar" if is_ar else "en"
    status_label = get_order_status_label(order.status, lang=lang_code)
    payment_label = get_payment_method_label(order.payment_method, lang=lang_code)
    whatsapp_number = getattr(settings, "LAYLA_WHATSAPP_NUMBER", "201061015541")
    if is_ar:
        wa_text = (
            f"مرحبًا مزرعة ليلى، أستفسر بخصوص طلبي رقم {order.order_number} "
            f"({status_label} · {payment_label}) بقيمة {order.total_amount} ج.م."
        )
    else:
        wa_text = (
            f"Hello Layla Farm, regarding my order #{order.order_number} "
            f"({status_label} · {payment_label}) for {order.total_amount} EGP."
        )
    whatsapp_url = f"https://wa.me/{whatsapp_number}?text={quote(wa_text)}"

    return render(
        request,
        "customers/order_detail.html",
        {
            "order": order,
            "whatsapp_url": whatsapp_url,
        },
    )
