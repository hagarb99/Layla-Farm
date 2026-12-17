from decimal import Decimal
import re
import uuid

from django.contrib.auth import authenticate, get_user_model
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import PermissionDenied, ValidationError
from django.core.validators import validate_email
from django.db import transaction
from django.db.models import Count, Max, Q, Sum, Value
from django.db.models.functions import Coalesce, Concat
from django.utils.text import slugify

from apps.orders.models import Order

User = get_user_model()

_ARABIC_INDIC_TRANS = str.maketrans("٠١٢٣٤٥٦٧٨٩", "0123456789")
_EG_MOBILE_RE = re.compile(r"^(?:01[0125]\d{8}|201[0125]\d{8})$")
_EG_LANDLINE_RE = re.compile(r"^(?:0[2-9]\d{7,8}|20[2-9]\d{7,8})$")


def normalize_email(raw_email):
    """Strip, lowercase, and validate an email address."""
    email = (raw_email or "").strip().lower()
    if not email:
        raise ValidationError("Email address is required.")
    validate_email(email)
    return email


def normalize_egyptian_phone(raw_phone):
    """
    Validate and normalize an Egyptian mobile or landline number into +20... format.
    Supports Arabic-Indic digits, spaces, dashes, leading '+', and '0020'.
    """
    text = (raw_phone or "").strip().translate(_ARABIC_INDIC_TRANS)
    digits = re.sub(r"\D", "", text)
    if digits.startswith("0020"):
        digits = digits[2:]

    if _EG_MOBILE_RE.match(digits):
        if digits.startswith("01"):
            return f"+20{digits[1:]}"
        return f"+{digits}"

    if _EG_LANDLINE_RE.match(digits):
        if digits.startswith("0"):
            return f"+20{digits[1:]}"
        return f"+{digits}"

    raise ValidationError(
        "Please enter a valid Egyptian phone number (e.g. 01012345678 or +201012345678)."
    )


def _split_full_name(full_name):
    cleaned = " ".join((full_name or "").strip().split())
    if not cleaned:
        return "", ""
    parts = cleaned.split(" ", 1)
    first_name = parts[0][:150]
    last_name = (parts[1] if len(parts) > 1 else "")[:150]
    return first_name, last_name


def generate_unique_customer_username(email):
    """Generate a unique internal username derived from the normalized email."""
    local_part = email.split("@", 1)[0]
    base_slug = slugify(local_part, allow_unicode=False).replace("-", "_") or "customer"
    base_slug = base_slug[:24]
    while True:
        candidate = f"cust_{base_slug}_{uuid.uuid4().hex[:6]}"
        if not User.objects.filter(username__iexact=candidate).exists():
            return candidate


def get_customer_profile(user):
    """Return CustomerProfile for an active non-staff customer, otherwise None."""
    if not user or not user.is_authenticated or not user.is_active:
        return None
    if user.is_staff or user.is_superuser:
        return None
    from .models import CustomerProfile

    return CustomerProfile.objects.select_related("user").filter(user=user).first()


@transaction.atomic
def register_customer(
    *,
    email,
    password,
    full_name,
    phone,
    default_address="",
    city_area="",
    marketing_opt_in=False,
):
    """
    Create a non-staff customer User + CustomerProfile atomically.
    Enforces case-insensitive unique email across all users without exposing account type.
    """
    from .models import CustomerProfile

    norm_email = normalize_email(email)
    norm_phone = normalize_egyptian_phone(phone)
    first_name, last_name = _split_full_name(full_name)
    if not first_name:
        raise ValidationError("Full name is required.")

    # Check against all existing users (customers and staff) with identical generic rejection
    if User.objects.filter(Q(email__iexact=norm_email) | Q(username__iexact=norm_email)).exists():
        raise ValidationError("Unable to create account with the provided details.")

    username = generate_unique_customer_username(norm_email)
    candidate_user = User(
        username=username,
        email=norm_email,
        first_name=first_name,
        last_name=last_name,
        is_staff=False,
        is_superuser=False,
        is_active=True,
    )
    validate_password(password, user=candidate_user)
    candidate_user.set_password(password)
    candidate_user.save()

    profile = CustomerProfile(
        user=candidate_user,
        phone=norm_phone,
        default_address=(default_address or "").strip(),
        city_area=(city_area or "").strip(),
        marketing_opt_in=bool(marketing_opt_in),
    )
    profile.full_clean()
    profile.save()
    return profile


def authenticate_customer(request, *, email, password):
    """
    Authenticate an active non-staff customer by email + password.
    Returns the User on success or None on failure (including staff or disabled accounts).
    """
    try:
        norm_email = normalize_email(email)
    except ValidationError:
        return None

    user_obj = (
        User.objects.filter(email__iexact=norm_email, is_staff=False, is_superuser=False)
        .select_related("customer_profile")
        .first()
    )
    if not user_obj or not user_obj.is_active:
        return None
    if not hasattr(user_obj, "customer_profile"):
        return None

    authenticated = authenticate(request, username=user_obj.username, password=password)
    if not authenticated or not authenticated.is_active or authenticated.is_staff:
        return None
    return authenticated


def get_customer_metrics_queryset():
    """
    Return CustomerProfile queryset strictly restricted to non-staff customers,
    annotated with all-orders count, Delivered-only total spent, and last order timestamp.
    """
    from .models import CustomerProfile

    return (
        CustomerProfile.objects.select_related("user")
        .filter(
            user__is_staff=False,
            user__is_superuser=False,
            user__admin_profile__isnull=True,
        )
        .annotate(
            full_name=Concat("user__first_name", Value(" "), "user__last_name"),
            orders_count=Count("user__orders", distinct=True),
            total_spent=Coalesce(
                Sum(
                    "user__orders__total_amount",
                    filter=Q(user__orders__status=Order.Status.DELIVERED),
                ),
                Decimal("0.00"),
            ),
            last_order_at=Max("user__orders__created_at"),
        )
        .order_by("-created_at")
    )


@transaction.atomic
def toggle_customer_active(*, actor_profile, target_profile):
    """Allow Super Admin only to activate or deactivate a non-staff customer account."""
    if not actor_profile or not actor_profile.is_super_admin:
        raise PermissionDenied("Only Super Admins can change customer account status.")

    target_user = target_profile.user
    if target_user.is_staff or target_user.is_superuser or hasattr(target_user, "admin_profile"):
        raise PermissionDenied("Cannot manage staff accounts from the Customers console.")

    target_user.is_active = not target_user.is_active
    target_user.save(update_fields=["is_active"])
    return target_profile


def format_profile_address(profile):
    """Combine saved address and city/area cleanly for checkout prefill."""
    if not profile:
        return ""
    addr = (profile.default_address or "").strip()
    city = (profile.city_area or "").strip()
    if addr and city and city.lower() not in addr.lower():
        return f"{addr}, {city}"
    return addr or city


@transaction.atomic
def update_customer_profile(
    profile,
    *,
    full_name,
    phone,
    default_address="",
    city_area="",
    marketing_opt_in=False,
):
    """Update editable customer profile fields (email remains immutable here)."""
    norm_phone = normalize_egyptian_phone(phone)
    first_name, last_name = _split_full_name(full_name)
    if not first_name:
        raise ValidationError("Full name is required.")

    user = profile.user
    user.first_name = first_name
    user.last_name = last_name
    user.save(update_fields=["first_name", "last_name"])

    profile.phone = norm_phone
    profile.default_address = (default_address or "").strip()
    profile.city_area = (city_area or "").strip()
    profile.marketing_opt_in = bool(marketing_opt_in)
    profile.full_clean()
    profile.save(
        update_fields=[
            "phone",
            "default_address",
            "city_area",
            "marketing_opt_in",
            "updated_at",
        ]
    )
    return profile
