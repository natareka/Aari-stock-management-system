from django.http import HttpRequest, HttpResponse, JsonResponse
from django.shortcuts import redirect, render
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_POST


@require_POST
def set_preferences(request: HttpRequest) -> HttpResponse:
    """Switch active storefront currency (INR / SGD) or delivery market (IN / SG)."""
    currency = request.POST.get("currency", "").upper()
    market = request.POST.get("market", "").upper()
    if currency in {"INR", "SGD"}:
        request.session["currency"] = currency
    if market in {"IN", "SG"}:
        request.session["market"] = market
        if not currency:
            request.session["currency"] = "SGD" if market == "SG" else "INR"

    if request.headers.get("X-Requested-With") == "XMLHttpRequest":
        return JsonResponse(
            {
                "ok": True,
                "currency": request.session.get("currency", "INR"),
                "market": request.session.get("market", "IN"),
            }
        )

    next_url = request.POST.get("next") or request.META.get("HTTP_REFERER") or "/"
    if not url_has_allowed_host_and_scheme(next_url, allowed_hosts={request.get_host()}):
        next_url = "/"
    return redirect(next_url)


POLICIES = {
    "shipping": {
        "title": "Shipping Policy (India & Singapore)",
        "sections": [
            (
                "India Delivery",
                "Standard delivery across India takes 3–6 business days. Orders above ₹1,499 qualify for FREE shipping; otherwise a flat ₹79 fee applies.",
            ),
            (
                "Singapore Delivery",
                "Express tracked air shipping to Singapore takes 5–8 business days. Orders above S$80 qualify for FREE shipping; otherwise a flat S$12 fee applies.",
            ),
            (
                "Custom Aari Blouses",
                "Hand-embroidered custom Aari blouses require 7–14 business days for artisan craftsmanship before dispatch.",
            ),
        ],
    },
    "returns": {
        "title": "Returns & Cancellation Policy",
        "sections": [
            (
                "Ready-to-Wear Returns",
                "Unworn, unwashed products with original tags can be returned or exchanged within 7 days of delivery.",
            ),
            (
                "Order Cancellations",
                "Orders can be cancelled directly from your Order History before shipment.",
            ),
            (
                "Custom Tailored Orders",
                "Custom stitched and bespoke Aari-work blouses are non-returnable unless there is a stitching defect or measurement error on our part.",
            ),
        ],
    },
    "privacy": {
        "title": "Privacy & Consent Policy",
        "sections": [
            (
                "Data Protection",
                "We store only essential account, shipping, and measurement details needed to fulfill your orders securely.",
            ),
            (
                "Marketing Consent",
                "Promotional emails and SMS collection alerts are sent only when you explicitly opt in.",
            ),
            (
                "Payment Security",
                "Payments are processed via Razorpay Checkout. Card or UPI credentials never touch or persist on our servers.",
            ),
        ],
    },
    "terms": {
        "title": "Terms of Service",
        "sections": [
            (
                "Pricing & Offers",
                "Prices are listed in INR (₹) with live SGD (S$) equivalents. Promotional coupons are subject to validity and minimum cart rules.",
            ),
            (
                "Artisan Craftsmanship",
                "Handcrafted Aari embroidery and silk weaves may exhibit subtle artisanal variations that celebrate authentic handwork.",
            ),
        ],
    },
}


def policy_page(request: HttpRequest, policy_slug: str) -> HttpResponse:
    policy = POLICIES.get(policy_slug)
    if not policy:
        return custom_404(request)
    return render(request, "pages/policy.html", {"policy": policy, "slug": policy_slug})


def about_page(request: HttpRequest) -> HttpResponse:
    return render(request, "pages/about.html")


def contact_page(request: HttpRequest) -> HttpResponse:
    return render(request, "pages/contact.html")


def custom_404(request: HttpRequest, exception=None) -> HttpResponse:
    return render(request, "errors/404.html", status=404)


def custom_500(request: HttpRequest) -> HttpResponse:
    return render(request, "errors/500.html", status=500)
