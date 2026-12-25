from django import forms
from django.contrib.auth import get_user_model
from django.contrib.auth.forms import AuthenticationForm
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.core.files.uploadedfile import UploadedFile

from apps.accounts.models import MODULE_PERMISSION_FIELDS, AdminProfile
from apps.catalog.models import Category, MeasurementUnit, Product
from apps.core.labels import get_order_status_choices, get_staff_role_choices
from apps.core.models import CmsPage, PageSection, SectionItem, SiteSettings
from apps.core.validators import optimize_image_to_webp, validate_uploaded_image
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

    def clean_image(self):
        return validate_uploaded_image(self.cleaned_data.get("image"))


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
            "is_coming_soon",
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
            "is_coming_soon": forms.CheckboxInput(attrs={"class": "form-check-input"}),
        }

    def clean_image(self):
        return validate_uploaded_image(self.cleaned_data.get("image"))


class OrderStatusForm(forms.Form):
    status = forms.ChoiceField(
        choices=Order.Status.choices,
        widget=forms.Select(attrs={"class": "form-select"}),
    )
    admin_notes = forms.CharField(
        required=False,
        widget=forms.Textarea(attrs={"class": "form-control", "rows": 3}),
    )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["status"].choices = get_order_status_choices()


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
    can_view_reports = forms.BooleanField(required=False, widget=forms.CheckboxInput(attrs={"class": "form-check-input"}))
    can_manage_cms = forms.BooleanField(required=False, widget=forms.CheckboxInput(attrs={"class": "form-check-input"}))
    can_manage_activities = forms.BooleanField(required=False, widget=forms.CheckboxInput(attrs={"class": "form-check-input"}))
    can_manage_community = forms.BooleanField(required=False, widget=forms.CheckboxInput(attrs={"class": "form-check-input"}))
    can_manage_gallery_content = forms.BooleanField(required=False, widget=forms.CheckboxInput(attrs={"class": "form-check-input"}))

    def __init__(self, *args, actor_profile, **kwargs):
        super().__init__(*args, **kwargs)
        self.actor_profile = actor_profile
        allowed_roles = set(actor_profile.manageable_roles())
        self.fields["role"].choices = get_staff_role_choices(allowed_roles=allowed_roles)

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

    def clean_password(self):
        password = self.cleaned_data.get("password") or ""
        candidate = User(
            username=(self.cleaned_data.get("username") or "").strip(),
            email=(self.cleaned_data.get("email") or "").strip(),
            first_name=(self.cleaned_data.get("first_name") or "").strip(),
            last_name=(self.cleaned_data.get("last_name") or "").strip(),
        )
        validate_password(password, user=candidate)
        return password


class TeamMemberEditForm(_BaseTeamMemberForm):
    new_password = forms.CharField(
        required=False,
        min_length=8,
        widget=forms.PasswordInput(attrs={"class": "form-control"}),
    )

    def __init__(self, *args, target_user=None, **kwargs):
        self.target_user = target_user
        super().__init__(*args, **kwargs)

    def clean_new_password(self):
        new_password = self.cleaned_data.get("new_password") or ""
        if not new_password:
            return ""
        candidate = self.target_user or User(
            email=(self.cleaned_data.get("email") or self.initial.get("email") or "").strip(),
            first_name=(self.cleaned_data.get("first_name") or self.initial.get("first_name") or "").strip(),
            last_name=(self.cleaned_data.get("last_name") or self.initial.get("last_name") or "").strip(),
        )
        validate_password(new_password, user=candidate)
        return new_password


class SiteSettingsForm(forms.ModelForm):
    class Meta:
        model = SiteSettings
        fields = [
            "site_name_en",
            "site_name_ar",
            "tagline_en",
            "tagline_ar",
            "mission_quote_en",
            "mission_quote_ar",
            "location_en",
            "location_ar",
            "whatsapp_number",
            "whatsapp_display",
            "contact_email",
            "facebook_url",
            "instagram_url",
            "google_maps_url",
            "footer_about_en",
            "footer_about_ar",
            "is_placeholder",
        ]
        widgets = {
            "site_name_en": forms.TextInput(attrs={"class": "form-control"}),
            "site_name_ar": forms.TextInput(attrs={"class": "form-control", "dir": "rtl"}),
            "tagline_en": forms.TextInput(attrs={"class": "form-control"}),
            "tagline_ar": forms.TextInput(attrs={"class": "form-control", "dir": "rtl"}),
            "mission_quote_en": forms.TextInput(attrs={"class": "form-control"}),
            "mission_quote_ar": forms.TextInput(attrs={"class": "form-control", "dir": "rtl"}),
            "location_en": forms.TextInput(attrs={"class": "form-control"}),
            "location_ar": forms.TextInput(attrs={"class": "form-control", "dir": "rtl"}),
            "whatsapp_number": forms.TextInput(attrs={"class": "form-control", "dir": "ltr"}),
            "whatsapp_display": forms.TextInput(attrs={"class": "form-control", "dir": "ltr"}),
            "contact_email": forms.TextInput(attrs={"class": "form-control"}),
            "facebook_url": forms.URLInput(attrs={"class": "form-control", "dir": "ltr"}),
            "instagram_url": forms.URLInput(attrs={"class": "form-control", "dir": "ltr"}),
            "google_maps_url": forms.URLInput(attrs={"class": "form-control", "dir": "ltr"}),
            "footer_about_en": forms.Textarea(attrs={"class": "form-control", "rows": 3}),
            "footer_about_ar": forms.Textarea(attrs={"class": "form-control", "rows": 3, "dir": "rtl"}),
            "is_placeholder": forms.CheckboxInput(attrs={"class": "form-check-input"}),
        }


class CmsPageForm(forms.ModelForm):
    class Meta:
        model = CmsPage
        fields = [
            "slug",
            "title_en",
            "title_ar",
            "eyebrow_en",
            "eyebrow_ar",
            "subtitle_en",
            "subtitle_ar",
            "meta_description_en",
            "meta_description_ar",
            "hero_image",
            "hero_image_alt_en",
            "hero_image_alt_ar",
            "hero_video_url",
            "display_order",
            "is_published",
            "show_in_nav",
            "show_in_footer",
            "has_placeholder",
        ]
        widgets = {
            "slug": forms.TextInput(attrs={"class": "form-control", "dir": "ltr"}),
            "title_en": forms.TextInput(attrs={"class": "form-control"}),
            "title_ar": forms.TextInput(attrs={"class": "form-control", "dir": "rtl"}),
            "eyebrow_en": forms.TextInput(attrs={"class": "form-control"}),
            "eyebrow_ar": forms.TextInput(attrs={"class": "form-control", "dir": "rtl"}),
            "subtitle_en": forms.Textarea(attrs={"class": "form-control", "rows": 3}),
            "subtitle_ar": forms.Textarea(attrs={"class": "form-control", "rows": 3, "dir": "rtl"}),
            "meta_description_en": forms.TextInput(attrs={"class": "form-control"}),
            "meta_description_ar": forms.TextInput(attrs={"class": "form-control", "dir": "rtl"}),
            "hero_image": forms.ClearableFileInput(attrs={"class": "form-control"}),
            "hero_image_alt_en": forms.TextInput(attrs={"class": "form-control"}),
            "hero_image_alt_ar": forms.TextInput(attrs={"class": "form-control", "dir": "rtl"}),
            "hero_video_url": forms.URLInput(attrs={"class": "form-control", "dir": "ltr", "placeholder": "https://www.youtube.com/watch?v=..."}),
            "display_order": forms.NumberInput(attrs={"class": "form-control", "min": 0}),
            "is_published": forms.CheckboxInput(attrs={"class": "form-check-input"}),
            "show_in_nav": forms.CheckboxInput(attrs={"class": "form-check-input"}),
            "show_in_footer": forms.CheckboxInput(attrs={"class": "form-check-input"}),
            "has_placeholder": forms.CheckboxInput(attrs={"class": "form-check-input"}),
        }

    def clean_hero_image(self):
        img = validate_uploaded_image(self.cleaned_data.get("hero_image"))
        if isinstance(img, UploadedFile):
            return optimize_image_to_webp(img, max_edge=1600, quality=82)
        return img


class PageSectionForm(forms.ModelForm):
    class Meta:
        model = PageSection
        fields = [
            "section_key",
            "layout_type",
            "eyebrow_en",
            "eyebrow_ar",
            "heading_en",
            "heading_ar",
            "body_en",
            "body_ar",
            "image",
            "image_alt_en",
            "image_alt_ar",
            "secondary_image",
            "secondary_image_alt_en",
            "secondary_image_alt_ar",
            "video_url",
            "cta_label_en",
            "cta_label_ar",
            "cta_url",
            "display_order",
            "is_published",
            "has_placeholder",
        ]
        widgets = {
            "section_key": forms.TextInput(attrs={"class": "form-control", "dir": "ltr"}),
            "layout_type": forms.Select(attrs={"class": "form-select"}),
            "eyebrow_en": forms.TextInput(attrs={"class": "form-control"}),
            "eyebrow_ar": forms.TextInput(attrs={"class": "form-control", "dir": "rtl"}),
            "heading_en": forms.TextInput(attrs={"class": "form-control"}),
            "heading_ar": forms.TextInput(attrs={"class": "form-control", "dir": "rtl"}),
            "body_en": forms.Textarea(attrs={"class": "form-control", "rows": 5}),
            "body_ar": forms.Textarea(attrs={"class": "form-control", "rows": 5, "dir": "rtl"}),
            "image": forms.ClearableFileInput(attrs={"class": "form-control"}),
            "image_alt_en": forms.TextInput(attrs={"class": "form-control"}),
            "image_alt_ar": forms.TextInput(attrs={"class": "form-control", "dir": "rtl"}),
            "secondary_image": forms.ClearableFileInput(attrs={"class": "form-control"}),
            "secondary_image_alt_en": forms.TextInput(attrs={"class": "form-control"}),
            "secondary_image_alt_ar": forms.TextInput(attrs={"class": "form-control", "dir": "rtl"}),
            "video_url": forms.URLInput(attrs={"class": "form-control", "dir": "ltr", "placeholder": "https://www.youtube.com/watch?v=... or https://vimeo.com/..."}),
            "cta_label_en": forms.TextInput(attrs={"class": "form-control"}),
            "cta_label_ar": forms.TextInput(attrs={"class": "form-control", "dir": "rtl"}),
            "cta_url": forms.TextInput(attrs={"class": "form-control", "dir": "ltr", "placeholder": "/shop/"}),
            "display_order": forms.NumberInput(attrs={"class": "form-control", "min": 0}),
            "is_published": forms.CheckboxInput(attrs={"class": "form-check-input"}),
            "has_placeholder": forms.CheckboxInput(attrs={"class": "form-check-input"}),
        }

    def __init__(self, *args, page=None, **kwargs):
        self.page = page
        super().__init__(*args, **kwargs)

    def clean_section_key(self):
        key = (self.cleaned_data.get("section_key") or "").strip()
        qs = PageSection.objects.filter(page=self.page or getattr(self.instance, "page", None), section_key=key)
        if self.instance and self.instance.pk:
            qs = qs.exclude(pk=self.instance.pk)
        if qs.exists():
            raise ValidationError("A section with this key already exists on this page.")
        return key

    def clean_image(self):
        img = validate_uploaded_image(self.cleaned_data.get("image"))
        if isinstance(img, UploadedFile):
            return optimize_image_to_webp(img, max_edge=1200, quality=82)
        return img

    def clean_secondary_image(self):
        img = validate_uploaded_image(self.cleaned_data.get("secondary_image"))
        if isinstance(img, UploadedFile):
            return optimize_image_to_webp(img, max_edge=1200, quality=82)
        return img


class SectionItemForm(forms.ModelForm):
    class Meta:
        model = SectionItem
        fields = [
            "title_en",
            "title_ar",
            "subtitle_en",
            "subtitle_ar",
            "body_en",
            "body_ar",
            "badge_en",
            "badge_ar",
            "icon_class",
            "image",
            "image_alt_en",
            "image_alt_ar",
            "video_url",
            "link_url",
            "display_order",
            "is_published",
            "has_placeholder",
        ]
        widgets = {
            "title_en": forms.TextInput(attrs={"class": "form-control"}),
            "title_ar": forms.TextInput(attrs={"class": "form-control", "dir": "rtl"}),
            "subtitle_en": forms.TextInput(attrs={"class": "form-control"}),
            "subtitle_ar": forms.TextInput(attrs={"class": "form-control", "dir": "rtl"}),
            "body_en": forms.Textarea(attrs={"class": "form-control", "rows": 4}),
            "body_ar": forms.Textarea(attrs={"class": "form-control", "rows": 4, "dir": "rtl"}),
            "badge_en": forms.TextInput(attrs={"class": "form-control"}),
            "badge_ar": forms.TextInput(attrs={"class": "form-control", "dir": "rtl"}),
            "icon_class": forms.Select(attrs={"class": "form-select"}),
            "image": forms.ClearableFileInput(attrs={"class": "form-control"}),
            "image_alt_en": forms.TextInput(attrs={"class": "form-control"}),
            "image_alt_ar": forms.TextInput(attrs={"class": "form-control", "dir": "rtl"}),
            "video_url": forms.URLInput(attrs={"class": "form-control", "dir": "ltr", "placeholder": "https://www.youtube.com/watch?v=..."}),
            "link_url": forms.TextInput(attrs={"class": "form-control", "dir": "ltr"}),
            "display_order": forms.NumberInput(attrs={"class": "form-control", "min": 0}),
            "is_published": forms.CheckboxInput(attrs={"class": "form-check-input"}),
            "has_placeholder": forms.CheckboxInput(attrs={"class": "form-check-input"}),
        }

    def clean_image(self):
        img = validate_uploaded_image(self.cleaned_data.get("image"))
        if isinstance(img, UploadedFile):
            return optimize_image_to_webp(img, max_edge=1200, quality=82)
        return img
