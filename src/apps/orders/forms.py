from django import forms
from django.utils.translation import gettext_lazy as _


class CODCheckoutForm(forms.Form):
    """Customer details form for Cash on Delivery checkout."""

    customer_name = forms.CharField(
        max_length=150,
        label=_("Full Name"),
        widget=forms.TextInput(attrs={"class": "form-control", "required": True}),
    )
    customer_phone = forms.CharField(
        max_length=30,
        label=_("Phone / WhatsApp Number"),
        widget=forms.TextInput(
            attrs={"class": "form-control", "placeholder": "+20 10...", "required": True}
        ),
    )
    delivery_address = forms.CharField(
        label=_("Delivery Address"),
        widget=forms.Textarea(attrs={"class": "form-control", "rows": 3, "required": True}),
    )
    notes = forms.CharField(
        required=False,
        label=_("Order Notes (Optional)"),
        widget=forms.Textarea(attrs={"class": "form-control", "rows": 2}),
    )
    save_to_profile = forms.BooleanField(
        required=False,
        initial=False,
        label=_("Save this address to my profile"),
        widget=forms.CheckboxInput(attrs={"class": "form-check-input"}),
    )
