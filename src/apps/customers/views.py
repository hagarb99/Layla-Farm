from django.contrib import messages
from django.contrib.auth import logout
from django.contrib.auth.views import (
    PasswordResetCompleteView,
    PasswordResetConfirmView,
    PasswordResetDoneView,
    PasswordResetView,
)
from django.core.exceptions import ValidationError
from django.shortcuts import redirect, render
from django.urls import reverse, reverse_lazy
from django.utils.http import url_has_allowed_host_and_scheme
from django.utils.translation import get_language
from django.views.decorators.http import require_POST

from apps.accounts.security import (
    clear_login_failures,
    is_login_rate_limited,
    login_preserving_cart,
    record_failed_login,
)

from .decorators import customer_required
from .forms import (
    CustomerLoginForm,
    CustomerPasswordResetForm,
    CustomerRegisterForm,
    CustomerSetPasswordForm,
)
from .services import authenticate_customer, get_customer_profile, register_customer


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
    """Minimal Phase 2 customer account landing page (expanded in Phase 3)."""
    return render(
        request,
        "customers/account_home.html",
        {"customer_profile": request.customer_profile},
    )
