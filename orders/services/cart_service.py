from decimal import Decimal
from django.db import transaction
from accounts.models import CustomerProfile
from orders.models import Cart, CartItem, Coupon, ShippingRule


def get_or_create_cart(request) -> Cart:
    if request.user.is_authenticated:
        cart, _ = Cart.objects.get_or_create(user=request.user)
        return cart
    if not request.session.session_key:
        request.session.create()
    session_key = request.session.session_key
    cart, _ = Cart.objects.get_or_create(session_key=session_key, user=None)
    return cart


def get_cart_item_count(request) -> int:
    if request.user.is_authenticated:
        cart = Cart.objects.filter(user=request.user).first()
    else:
        sk = request.session.session_key
        if not sk:
            return 0
        cart = Cart.objects.filter(session_key=sk, user=None).first()
    if not cart:
        return 0
    return sum(item.quantity for item in cart.items.all())


@transaction.atomic
def merge_session_cart_to_user(session_key: str, user) -> None:
    guest_cart = Cart.objects.filter(session_key=session_key, user=None).first()
    if not guest_cart:
        return
    user_cart, _ = Cart.objects.get_or_create(user=user)
    for item in guest_cart.items.select_related("product", "variant"):
        existing = CartItem.objects.filter(
            cart=user_cart, product=item.product, variant=item.variant
        ).first()
        if existing:
            existing.quantity += item.quantity
            existing.save(update_fields=["quantity"])
        else:
            CartItem.objects.create(
                cart=user_cart,
                product=item.product,
                variant=item.variant,
                quantity=item.quantity,
            )
    if guest_cart.coupon_code and not user_cart.coupon_code:
        user_cart.coupon_code = guest_cart.coupon_code
        user_cart.save(update_fields=["coupon_code"])
    guest_cart.delete()


def compute_shipping_fee_inr(subtotal_after_discount: Decimal, country: str) -> Decimal:
    rule = ShippingRule.objects.filter(country=country, is_active=True).first()
    if rule:
        if subtotal_after_discount >= rule.free_above_inr:
            return Decimal("0.00")
        return rule.flat_fee_inr
    # Safe defaults if ShippingRule has not been seeded yet
    if country == "SG":
        return Decimal("0.00") if subtotal_after_discount >= Decimal("5000.00") else Decimal("750.00")
    return Decimal("0.00") if subtotal_after_discount >= Decimal("1499.00") else Decimal("79.00")


def calculate_cart_summary(
    cart: Cart,
    country: str = "IN",
    user=None,
    use_referral_credit: bool = False,
    payment_method: str = "UPI",
) -> dict:
    from orders.services.razorpay_service import compute_cod_fee_inr

    items = list(cart.items.select_related("product", "variant").prefetch_related("product__images"))
    subtotal_inr = sum((item.line_total_inr for item in items), Decimal("0.00"))

    coupon = None
    discount_inr = Decimal("0.00")
    coupon_error = ""
    if cart.coupon_code:
        coupon = Coupon.objects.filter(code__iexact=cart.coupon_code).first()
        if not coupon or not coupon.is_currently_valid():
            coupon_error = "Coupon is invalid or expired."
        elif subtotal_inr < coupon.min_order_inr:
            coupon_error = f"Minimum order of ₹{int(coupon.min_order_inr)} required for {coupon.code}."
        else:
            discount_inr = coupon.compute_discount_inr(subtotal_inr)

    referral_credit_used_inr = Decimal("0.00")
    available_referral_inr = Decimal("0.00")
    if user and getattr(user, "is_authenticated", False):
        profile, _ = CustomerProfile.objects.get_or_create(user=user)
        available_referral_inr = profile.referral_credit_inr
        if use_referral_credit and available_referral_inr > 0:
            remaining = max(Decimal("0.00"), subtotal_inr - discount_inr)
            referral_credit_used_inr = min(available_referral_inr, remaining)

    net_subtotal = max(Decimal("0.00"), subtotal_inr - discount_inr - referral_credit_used_inr)
    shipping_fee_inr = compute_shipping_fee_inr(net_subtotal, country) if items else Decimal("0.00")
    cod_fee_inr = compute_cod_fee_inr(payment_method, net_subtotal) if items else Decimal("0.00")
    total_inr = (net_subtotal + shipping_fee_inr + cod_fee_inr).quantize(Decimal("0.01"))

    return {
        "items": items,
        "subtotal_inr": subtotal_inr,
        "net_subtotal_inr": net_subtotal,
        "coupon": coupon,
        "coupon_error": coupon_error,
        "discount_inr": discount_inr,
        "available_referral_inr": available_referral_inr,
        "referral_credit_used_inr": referral_credit_used_inr,
        "shipping_fee_inr": shipping_fee_inr,
        "cod_fee_inr": cod_fee_inr,
        "total_inr": total_inr,
    }
