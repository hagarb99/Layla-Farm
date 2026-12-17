from django import forms
from django.contrib.auth import get_user_model
from django.contrib.auth.forms import PasswordChangeForm, PasswordResetForm, SetPasswordForm
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.db.models import Q
from django.utils.translation import get_language

from .services import normalize_egyptian_phone, normalize_email

User = get_user_model()


def _is_arabic():
    return (get_language() or "en").startswith("ar")


class CustomerRegisterForm(forms.Form):
    """Customer storefront registration form with email/phone normalization, honeypot, and privacy consent."""

    full_name = forms.CharField(
        max_length=150,
        widget=forms.TextInput(attrs={"class": "form-control", "autocomplete": "name", "required": True}),
    )
    email = forms.EmailField(
        widget=forms.EmailInput(attrs={"class": "form-control", "autocomplete": "email", "required": True}),
    )
    phone = forms.CharField(
        max_length=25,
        widget=forms.TextInput(
            attrs={"class": "form-control", "autocomplete": "tel", "dir": "ltr", "required": True}
        ),
    )
    password1 = forms.CharField(
        widget=forms.PasswordInput(
            attrs={"class": "form-control", "autocomplete": "new-password", "required": True}
        ),
    )
    password2 = forms.CharField(
        widget=forms.PasswordInput(
            attrs={"class": "form-control", "autocomplete": "new-password", "required": True}
        ),
    )
    accept_privacy = forms.BooleanField(
        required=True,
        widget=forms.CheckboxInput(attrs={"class": "form-check-input", "required": True}),
    )
    # Hidden honeypot field (never filled by human visitors)
    website = forms.CharField(
        required=False,
        widget=forms.TextInput(
            attrs={
                "class": "lf-hp-field",
                "tabindex": "-1",
                "autocomplete": "off",
                "aria-hidden": "true",
            }
        ),
    )

    def clean_website(self):
        value = (self.cleaned_data.get("website") or "").strip()
        if value:
            raise ValidationError(
                "تعذر إكمال التسجيل." if _is_arabic() else "Unable to complete registration."
            )
        return ""

    def clean_full_name(self):
        name = " ".join((self.cleaned_data.get("full_name") or "").split())
        if len(name) < 2:
            raise ValidationError(
                "يرجى إدخال الاسم الكامل." if _is_arabic() else "Please enter your full name."
            )
        return name

    def clean_email(self):
        try:
            email = normalize_email(self.cleaned_data.get("email"))
        except ValidationError:
            raise ValidationError(
                "يرجى إدخال بريد إلكتروني صحيح."
                if _is_arabic()
                else "Please enter a valid email address."
            )

        if User.objects.filter(Q(email__iexact=email) | Q(username__iexact=email)).exists():
            # Neutral message: never confirm whether email belongs to staff or customer
            raise ValidationError(
                "تعذر إنشاء الحساب بهذه البيانات. جرّب تسجيل الدخول أو استعادة كلمة المرور."
                if _is_arabic()
                else "Unable to create an account with these details. Try signing in or resetting your password."
            )
        return email

    def clean_phone(self):
        try:
            return normalize_egyptian_phone(self.cleaned_data.get("phone"))
        except ValidationError:
            raise ValidationError(
                "يرجى إدخال رقم هاتف مصري صحيح (مثال: 01012345678)."
                if _is_arabic()
                else "Please enter a valid Egyptian phone number (e.g. 01012345678)."
            )

    def clean_accept_privacy(self):
        accepted = self.cleaned_data.get("accept_privacy")
        if not accepted:
            raise ValidationError(
                "يجب الموافقة على سياسة الخصوصية للمتابعة."
                if _is_arabic()
                else "You must accept the privacy policy to register."
            )
        return accepted

    def clean(self):
        cleaned = super().clean()
        pw1 = cleaned.get("password1")
        pw2 = cleaned.get("password2")
        if pw1 and pw2 and pw1 != pw2:
            self.add_error(
                "password2",
                "كلمتا المرور غير متطابقتين."
                if _is_arabic()
                else "The two password fields do not match.",
            )
            return cleaned

        if pw1:
            candidate = User(
                username=cleaned.get("email") or "customer",
                email=cleaned.get("email") or "",
                first_name=(cleaned.get("full_name") or "").split(" ", 1)[0],
            )
            try:
                validate_password(pw1, user=candidate)
            except ValidationError as exc:
                self.add_error("password1", exc)
        return cleaned


class CustomerLoginForm(forms.Form):
    """Customer sign-in form authenticating with email + password."""

    email = forms.EmailField(
        widget=forms.EmailInput(
            attrs={"class": "form-control", "autocomplete": "email", "required": True}
        ),
    )
    password = forms.CharField(
        widget=forms.PasswordInput(
            attrs={"class": "form-control", "autocomplete": "current-password", "required": True}
        ),
    )

    def clean_email(self):
        return (self.cleaned_data.get("email") or "").strip().lower()


class CustomerPasswordResetForm(PasswordResetForm):
    """Password reset form restricted exclusively to active non-staff customer accounts."""

    email = forms.EmailField(
        max_length=254,
        widget=forms.EmailInput(
            attrs={"class": "form-control", "autocomplete": "email", "required": True}
        ),
    )

    def get_users(self, email):
        try:
            norm_email = normalize_email(email)
        except ValidationError:
            return iter(())
        active_customers = (
            User.objects.filter(
                email__iexact=norm_email,
                is_active=True,
                is_staff=False,
                is_superuser=False,
                customer_profile__isnull=False,
            )
            .select_related("customer_profile")
        )
        return (u for u in active_customers if u.has_usable_password())


class CustomerSetPasswordForm(SetPasswordForm):
    """Bootstrap-styled set-password form for password reset confirmation."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field in self.fields.values():
            field.widget.attrs.update({"class": "form-control"})


class CustomerProfileForm(forms.Form):
    """Editable profile and saved delivery address form (email is intentionally read-only)."""

    full_name = forms.CharField(
        max_length=150,
        widget=forms.TextInput(attrs={"class": "form-control", "autocomplete": "name", "required": True}),
    )
    phone = forms.CharField(
        max_length=25,
        widget=forms.TextInput(
            attrs={"class": "form-control", "autocomplete": "tel", "dir": "ltr", "required": True}
        ),
    )
    city_area = forms.CharField(
        max_length=120,
        required=False,
        widget=forms.TextInput(attrs={"class": "form-control", "autocomplete": "address-level2"}),
    )
    default_address = forms.CharField(
        required=False,
        widget=forms.Textarea(
            attrs={"class": "form-control", "style": "height: 108px;", "autocomplete": "street-address"}
        ),
    )
    marketing_opt_in = forms.BooleanField(
        required=False,
        widget=forms.CheckboxInput(attrs={"class": "form-check-input"}),
    )

    def clean_full_name(self):
        name = " ".join((self.cleaned_data.get("full_name") or "").split())
        if len(name) < 2:
            raise ValidationError(
                "يرجى إدخال الاسم الكامل." if _is_arabic() else "Please enter your full name."
            )
        return name

    def clean_phone(self):
        try:
            return normalize_egyptian_phone(self.cleaned_data.get("phone"))
        except ValidationError:
            raise ValidationError(
                "يرجى إدخال رقم هاتف مصري صحيح (مثال: 01012345678)."
                if _is_arabic()
                else "Please enter a valid Egyptian phone number (e.g. 01012345678)."
            )


class CustomerPasswordChangeForm(PasswordChangeForm):
    """Customer password change form requiring current password verification."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field in self.fields.values():
            field.widget.attrs.update({"class": "form-control"})
