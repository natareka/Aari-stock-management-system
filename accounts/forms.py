from django import forms
from django.contrib.auth import authenticate
from django.contrib.auth.forms import UserCreationForm
from django.contrib.auth.models import User

from accounts.models import Address, CustomerProfile


class SignInForm(forms.Form):
    identifier = forms.CharField(
        label="Email or Username",
        max_length=150,
        widget=forms.TextInput(attrs={"placeholder": "you@example.com or username", "autocomplete": "username"}),
    )
    password = forms.CharField(
        label="Password",
        widget=forms.PasswordInput(attrs={"placeholder": "Enter your password", "autocomplete": "current-password"}),
    )
    remember_me = forms.BooleanField(required=False, initial=True, label="Keep me signed in")

    def clean(self):
        cleaned = super().clean()
        identifier = (cleaned.get("identifier") or "").strip()
        password = cleaned.get("password") or ""
        if not identifier or not password:
            return cleaned

        username = identifier
        if "@" in identifier:
            user_obj = User.objects.filter(email__iexact=identifier).first()
            if user_obj:
                username = user_obj.username

        user = authenticate(username=username, password=password)
        if user is None:
            raise forms.ValidationError("Invalid email/username or password.")
        if not user.is_active:
            raise forms.ValidationError("This account has been deactivated.")
        cleaned["user"] = user
        return cleaned


class RegistrationForm(UserCreationForm):
    first_name = forms.CharField(max_length=80, required=True)
    last_name = forms.CharField(max_length=80, required=False)
    email = forms.EmailField(required=True)
    phone = forms.CharField(max_length=20, required=False, help_text="Include country code e.g. +91 or +65")
    preferred_market = forms.ChoiceField(choices=CustomerProfile.MARKET_CHOICES, initial="IN")
    referral_code = forms.CharField(max_length=16, required=False, label="Referral Code (Optional)")
    marketing_email_consent = forms.BooleanField(
        required=False, initial=True, label="Receive new collection & festival offers via email"
    )
    marketing_sms_consent = forms.BooleanField(
        required=False, initial=False, label="Receive order & festival offer SMS updates"
    )

    class Meta:
        model = User
        fields = ("username", "first_name", "last_name", "email", "password1", "password2")

    def clean_email(self):
        email = self.cleaned_data["email"].strip().lower()
        if User.objects.filter(email__iexact=email).exists():
            raise forms.ValidationError("An account with this email address already exists.")
        return email

    def clean_referral_code(self):
        code = (self.cleaned_data.get("referral_code") or "").strip().upper()
        if code and not CustomerProfile.objects.filter(referral_code__iexact=code).exists():
            raise forms.ValidationError("The referral code entered was not found.")
        return code


class ProfileUpdateForm(forms.ModelForm):
    first_name = forms.CharField(max_length=80, required=True)
    last_name = forms.CharField(max_length=80, required=False)
    email = forms.EmailField(required=True)

    class Meta:
        model = CustomerProfile
        fields = [
            "phone",
            "preferred_market",
            "preferred_currency",
            "marketing_email_consent",
            "marketing_sms_consent",
        ]

    def __init__(self, *args, user: User, **kwargs):
        super().__init__(*args, **kwargs)
        self.user = user
        self.fields["first_name"].initial = user.first_name
        self.fields["last_name"].initial = user.last_name
        self.fields["email"].initial = user.email

    def clean_email(self):
        email = self.cleaned_data["email"].strip().lower()
        if User.objects.filter(email__iexact=email).exclude(pk=self.user.pk).exists():
            raise forms.ValidationError("Another user already uses this email.")
        return email

    def save(self, commit=True):
        profile = super().save(commit=False)
        self.user.first_name = self.cleaned_data["first_name"].strip()
        self.user.last_name = self.cleaned_data["last_name"].strip()
        self.user.email = self.cleaned_data["email"].strip()
        if commit:
            self.user.save()
            profile.save()
        return profile


class AddressForm(forms.ModelForm):
    class Meta:
        model = Address
        fields = [
            "full_name",
            "phone",
            "address_line_1",
            "address_line_2",
            "city",
            "state",
            "postal_code",
            "country",
            "is_default",
        ]
