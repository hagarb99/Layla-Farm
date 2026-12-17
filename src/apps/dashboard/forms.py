from django import forms
from django.contrib.auth import get_user_model
from django.contrib.auth.forms import AuthenticationForm
from django.core.exceptions import ValidationError

from apps.accounts.models import MODULE_PERMISSION_FIELDS, AdminProfile
from apps.catalog.models import Category, MeasurementUnit, Product
from apps.orders.models import Order

User = get_user_model()


class DashboardLoginForm(AuthenticationForm):
    """Bootstrap-styled login form for Admin Dashboard."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field in self.fields.values():
            field.widget.attrs.update({"class": "form-control"})


class CategoryForm(forms.ModelForm):
    class Meta:
        model = Category
        fields = ["name_en", "name_ar", "display_order", "image", "is_active"]
        widgets = {
            "name_en": forms.TextInput(attrs={"class": "form-control"}),
            "name_ar": forms.TextInput(attrs={"class": "form-control", "dir": "rtl"}),
            "display_order": forms.NumberInput(attrs={"class": "form-control", "min": 0}),
            "image": forms.ClearableFileInput(attrs={"class": "form-control"}),
            "is_active": forms.CheckboxInput(attrs={"class": "form-check-input"}),
        }


class MeasurementUnitForm(forms.ModelForm):
    class Meta:
        model = MeasurementUnit
        fields = ["name_en", "name_ar", "symbol_en", "symbol_ar", "is_active"]
        widgets = {
            "name_en": forms.TextInput(attrs={"class": "form-control"}),
            "name_ar": forms.TextInput(attrs={"class": "form-control", "dir": "rtl"}),
            "symbol_en": forms.TextInput(attrs={"class": "form-control"}),
            "symbol_ar": forms.TextInput(attrs={"class": "form-control", "dir": "rtl"}),
            "is_active": forms.CheckboxInput(attrs={"class": "form-check-input"}),
        }


class ProductForm(forms.ModelForm):
    class Meta:
        model = Product
        fields = [
            "category",
            "unit",
            "sku",
            "name_en",
            "name_ar",
            "description_en",
            "description_ar",
            "price",
            "stock_quantity",
            "image",
            "is_active",
        ]
        widgets = {
            "category": forms.Select(attrs={"class": "form-select"}),
            "unit": forms.Select(attrs={"class": "form-select"}),
            "sku": forms.TextInput(attrs={"class": "form-control"}),
            "name_en": forms.TextInput(attrs={"class": "form-control"}),
            "name_ar": forms.TextInput(attrs={"class": "form-control", "dir": "rtl"}),
            "description_en": forms.Textarea(attrs={"class": "form-control", "rows": 3}),
            "description_ar": forms.Textarea(attrs={"class": "form-control", "rows": 3, "dir": "rtl"}),
            "price": forms.NumberInput(attrs={"class": "form-control", "step": "0.01", "min": "0.01"}),
            "stock_quantity": forms.NumberInput(attrs={"class": "form-control", "min": 0}),
            "image": forms.ClearableFileInput(attrs={"class": "form-control"}),
            "is_active": forms.CheckboxInput(attrs={"class": "form-check-input"}),
        }


class OrderStatusForm(forms.Form):
    status = forms.ChoiceField(
        choices=Order.Status.choices,
        widget=forms.Select(attrs={"class": "form-select"}),
    )
    admin_notes = forms.CharField(
        required=False,
        widget=forms.Textarea(attrs={"class": "form-control", "rows": 3}),
    )


class _BaseTeamMemberForm(forms.Form):
    """Shared role and module-permission fields constrained by actor's RBAC tier."""

    email = forms.EmailField(
        required=False,
        widget=forms.EmailInput(attrs={"class": "form-control"}),
    )
    first_name = forms.CharField(
        max_length=150,
        required=False,
        widget=forms.TextInput(attrs={"class": "form-control"}),
    )
    last_name = forms.CharField(
        max_length=150,
        required=False,
        widget=forms.TextInput(attrs={"class": "form-control"}),
    )
    role = forms.ChoiceField(
        choices=AdminProfile.Role.choices,
        widget=forms.Select(attrs={"class": "form-select"}),
    )
    is_active = forms.BooleanField(
        required=False,
        initial=True,
        widget=forms.CheckboxInput(attrs={"class": "form-check-input"}),
    )

    can_manage_products = forms.BooleanField(required=False, widget=forms.CheckboxInput(attrs={"class": "form-check-input"}))
    can_manage_categories = forms.BooleanField(required=False, widget=forms.CheckboxInput(attrs={"class": "form-check-input"}))
    can_manage_units = forms.BooleanField(required=False, widget=forms.CheckboxInput(attrs={"class": "form-check-input"}))
    can_manage_orders = forms.BooleanField(required=False, widget=forms.CheckboxInput(attrs={"class": "form-check-input"}))
    can_view_customers = forms.BooleanField(required=False, widget=forms.CheckboxInput(attrs={"class": "form-check-input"}))
    can_manage_activities = forms.BooleanField(required=False, widget=forms.CheckboxInput(attrs={"class": "form-check-input"}))
    can_manage_community = forms.BooleanField(required=False, widget=forms.CheckboxInput(attrs={"class": "form-check-input"}))
    can_manage_gallery_content = forms.BooleanField(required=False, widget=forms.CheckboxInput(attrs={"class": "form-check-input"}))

    def __init__(self, *args, actor_profile, **kwargs):
        super().__init__(*args, **kwargs)
        self.actor_profile = actor_profile
        allowed_roles = set(actor_profile.manageable_roles())
        self.fields["role"].choices = [
            (val, label) for val, label in AdminProfile.Role.choices if val in allowed_roles
        ]

        actor_perms = actor_profile.granted_module_permissions()
        self.disabled_perm_fields = set()
        for field_name in MODULE_PERMISSION_FIELDS:
            if not actor_profile.is_super_admin and field_name not in actor_perms:
                self.fields[field_name].disabled = True
                self.disabled_perm_fields.add(field_name)

    def extracted_permissions(self):
        return {field: bool(self.cleaned_data.get(field, False)) for field in MODULE_PERMISSION_FIELDS}

    def clean(self):
        cleaned = super().clean()
        if not self.actor_profile.is_super_admin:
            for field_name in self.disabled_perm_fields:
                raw_val = self.data.get(field_name)
                if raw_val is not None and str(raw_val).strip().lower() not in ("", "false", "0", "off"):
                    raise ValidationError("Admins can only assign module permissions that they hold themselves.")
        return cleaned


class TeamMemberCreateForm(_BaseTeamMemberForm):
    username = forms.CharField(
        max_length=150,
        widget=forms.TextInput(attrs={"class": "form-control", "required": True}),
    )
    password = forms.CharField(
        min_length=8,
        widget=forms.PasswordInput(attrs={"class": "form-control", "required": True}),
    )

    def clean_username(self):
        username = self.cleaned_data["username"].strip()
        if User.objects.filter(username__iexact=username).exists():
            raise ValidationError("A user with this username already exists.")
        return username


class TeamMemberEditForm(_BaseTeamMemberForm):
    new_password = forms.CharField(
        required=False,
        min_length=8,
        widget=forms.PasswordInput(attrs={"class": "form-control"}),
    )
