from decimal import Decimal
from django.contrib import messages
from django.contrib.auth import login, logout
from django.contrib.auth.decorators import login_required
from django.http import HttpRequest, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils.http import url_has_allowed_host_and_scheme

from accounts.forms import AddressForm, ProfileUpdateForm, RegistrationForm, SignInForm
from accounts.models import Address, CustomerProfile


def _safe_next(request: HttpRequest, fallback: str = "/") -> str:
    next_url = request.POST.get("next") or request.GET.get("next") or fallback
    if not url_has_allowed_host_and_scheme(next_url, allowed_hosts={request.get_host()}):
        return fallback
    return next_url


def login_view(request: HttpRequest) -> HttpResponse:
    if request.user.is_authenticated:
        return redirect("catalog:home")

    form = SignInForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        user = form.cleaned_data["user"]
        session_key = request.session.session_key
        login(request, user)
        if not form.cleaned_data.get("remember_me"):
            request.session.set_expiry(0)

        # Merge guest cart into user cart if orders app is ready
        try:
            from orders.services.cart_service import merge_session_cart_to_user

            if session_key:
                merge_session_cart_to_user(session_key, user)
        except Exception:
            pass

        profile, _ = CustomerProfile.objects.get_or_create(user=user)
        request.session["currency"] = profile.preferred_currency
        request.session["market"] = profile.preferred_market
        messages.success(request, f"Welcome back, {user.first_name or user.username}!")
        return redirect(_safe_next(request, "/"))

    return render(request, "accounts/login.html", {"form": form, "next": request.GET.get("next", "")})


def register_view(request: HttpRequest) -> HttpResponse:
    if request.user.is_authenticated:
        return redirect("catalog:home")

    form = RegistrationForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        session_key = request.session.session_key
        user = form.save(commit=False)
        user.first_name = form.cleaned_data["first_name"].strip()
        user.last_name = form.cleaned_data["last_name"].strip()
        user.email = form.cleaned_data["email"]
        user.save()

        profile, _ = CustomerProfile.objects.get_or_create(user=user)
        profile.phone = form.cleaned_data.get("phone", "").strip()
        profile.preferred_market = form.cleaned_data.get("preferred_market", "IN")
        profile.preferred_currency = "SGD" if profile.preferred_market == "SG" else "INR"
        profile.marketing_email_consent = bool(form.cleaned_data.get("marketing_email_consent"))
        profile.marketing_sms_consent = bool(form.cleaned_data.get("marketing_sms_consent"))

        ref_code = form.cleaned_data.get("referral_code")
        if ref_code:
            referrer_profile = CustomerProfile.objects.filter(referral_code__iexact=ref_code).first()
            if referrer_profile and referrer_profile.user != user:
                profile.referred_by = referrer_profile.user
                profile.referral_credit_inr += Decimal("150.00")
                referrer_profile.referral_credit_inr += Decimal("150.00")
                referrer_profile.save(update_fields=["referral_credit_inr"])
        profile.save()

        login(request, user)
        try:
            from orders.services.cart_service import merge_session_cart_to_user

            if session_key:
                merge_session_cart_to_user(session_key, user)
        except Exception:
            pass

        request.session["currency"] = profile.preferred_currency
        request.session["market"] = profile.preferred_market

        try:
            from notifications.services.notification_service import send_registration_notifications

            send_registration_notifications(user)
        except Exception:
            pass

        messages.success(
            request,
            "Account created! Use welcome coupon WELCOME15 for 15% off your first order.",
        )
        return redirect(_safe_next(request, "/"))

    return render(request, "accounts/register.html", {"form": form})


def logout_view(request: HttpRequest) -> HttpResponse:
    logout(request)
    messages.info(request, "You have been signed out safely.")
    return redirect("catalog:home")


@login_required
def profile_view(request: HttpRequest) -> HttpResponse:
    profile, _ = CustomerProfile.objects.get_or_create(user=request.user)
    form = ProfileUpdateForm(request.POST or None, instance=profile, user=request.user)
    if request.method == "POST" and form.is_valid():
        updated = form.save()
        request.session["currency"] = updated.preferred_currency
        request.session["market"] = updated.preferred_market
        messages.success(request, "Your profile and communication preferences were updated.")
        return redirect("accounts:profile")

    addresses = Address.objects.filter(user=request.user)
    return render(
        request,
        "accounts/profile.html",
        {
            "form": form,
            "profile": profile,
            "addresses": addresses,
            "address_form": AddressForm(),
        },
    )


@login_required
def address_add_view(request: HttpRequest) -> HttpResponse:
    if request.method == "POST":
        form = AddressForm(request.POST)
        if form.is_valid():
            addr = form.save(commit=False)
            addr.user = request.user
            if not Address.objects.filter(user=request.user).exists():
                addr.is_default = True
            addr.save()
            messages.success(request, "Delivery address saved.")
        else:
            messages.error(request, "Please check the address fields and try again.")
    return redirect(_safe_next(request, "/accounts/profile/"))


@login_required
def address_delete_view(request: HttpRequest, pk: int) -> HttpResponse:
    addr = get_object_or_404(Address, pk=pk, user=request.user)
    if request.method == "POST":
        addr.delete()
        messages.info(request, "Address removed.")
    return redirect("accounts:profile")


@login_required
def address_default_view(request: HttpRequest, pk: int) -> HttpResponse:
    addr = get_object_or_404(Address, pk=pk, user=request.user)
    if request.method == "POST":
        addr.is_default = True
        addr.save()
        messages.success(request, "Default delivery address updated.")
    return redirect("accounts:profile")
