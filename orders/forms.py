from django import forms
from orders.models import Order, ReturnCancellationRequest
from orders.services.razorpay_service import (
    IN_MOBILE_REGEX,
    IN_PIN_REGEX,
    NETBANKING_BANKS,
    SG_MOBILE_REGEX,
    SG_POSTAL_REGEX,
    validate_netbanking_bank,
    validate_upi_vpa,
)


class CheckoutAddressForm(forms.Form):
    shipping_full_name = forms.CharField(max_length=120, label="Full Name")
    shipping_phone = forms.CharField(
        max_length=20,
        label="Mobile Number",
        widget=forms.TextInput(attrs={"placeholder": "+91 9876543210 or +65 91234567"}),
    )
    shipping_address = forms.CharField(
        widget=forms.Textarea(attrs={"rows": 2, "placeholder": "House/Flat, Street, Landmark"}),
        label="Street Address",
    )
    shipping_city = forms.CharField(max_length=100, label="City")
    shipping_state = forms.CharField(max_length=100, required=False, label="State / Region")
    shipping_postal_code = forms.CharField(
        max_length=20,
        label="PIN / Postal Code",
        widget=forms.TextInput(attrs={"placeholder": "6-digit PIN / Postal Code"}),
    )
    shipping_country = forms.ChoiceField(
        choices=[("IN", "India"), ("SG", "Singapore")], label="Delivery Country"
    )
    payment_method = forms.ChoiceField(
        choices=Order.PAYMENT_METHOD_CHOICES,
        initial="UPI",
        widget=forms.RadioSelect,
        label="Payment Method",
    )
    upi_id = forms.CharField(
        max_length=100,
        required=False,
        label="UPI ID (Optional — or scan QR on next step)",
        widget=forms.TextInput(attrs={"placeholder": "e.g. priya@okicici or 9876543210@ybl"}),
    )
    netbanking_bank = forms.ChoiceField(
        choices=[("", "-- Select Bank --")] + list(NETBANKING_BANKS.items()),
        required=False,
        label="Preferred Bank (For Net Banking)",
    )
    use_referral_credit = forms.BooleanField(
        required=False, initial=False, label="Apply my referral wallet credit"
    )
    notes = forms.CharField(
        required=False, widget=forms.Textarea(attrs={"rows": 2}), label="Delivery / Tailoring Note"
    )

    def clean(self):
        cleaned = super().clean()
        country = cleaned.get("shipping_country", "IN")
        phone = (cleaned.get("shipping_phone") or "").strip()
        postal = (cleaned.get("shipping_postal_code") or "").strip()
        method = cleaned.get("payment_method", "UPI")
        upi_id = (cleaned.get("upi_id") or "").strip()
        bank = (cleaned.get("netbanking_bank") or "").strip()

        if country == "IN":
            if postal and not IN_PIN_REGEX.match(postal):
                self.add_error("shipping_postal_code", "Enter a valid 6-digit Indian PIN code (e.g. 600017).")
            if phone and not IN_MOBILE_REGEX.match(phone):
                self.add_error("shipping_phone", "Enter a valid 10-digit Indian mobile number.")
        elif country == "SG":
            if postal and not SG_POSTAL_REGEX.match(postal):
                self.add_error("shipping_postal_code", "Enter a valid 6-digit Singapore postal code.")
            if phone and not SG_MOBILE_REGEX.match(phone):
                self.add_error("shipping_phone", "Enter a valid 8-digit Singapore mobile number.")

        if method == "UPI" and upi_id:
            ok, res = validate_upi_vpa(upi_id)
            if not ok:
                self.add_error("upi_id", res)
            else:
                cleaned["upi_id"] = res

        if method == "NETBANKING" and bank:
            ok, res = validate_netbanking_bank(bank)
            if not ok:
                self.add_error("netbanking_bank", res)

        if method == "COD" and country != "IN":
            self.add_error("payment_method", "Cash on Delivery (COD) is available only for India delivery addresses.")

        return cleaned


class ReturnCancellationForm(forms.ModelForm):
    class Meta:
        model = ReturnCancellationRequest
        fields = ["request_type", "reason"]
        widgets = {
            "reason": forms.Textarea(
                attrs={"rows": 3, "placeholder": "Please share the reason for cancellation or return..."}
            ),
        }
