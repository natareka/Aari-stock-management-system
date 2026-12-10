from django.conf import settings
from catalog.models import Category, WishlistItem


def storefront_context(request):
    currency = request.session.get("currency") or settings.DEFAULT_CURRENCY
    if currency not in {"INR", "SGD"}:
        currency = "INR"
    market = request.session.get("market") or ("SG" if currency == "SGD" else "IN")

    nav_categories = Category.objects.filter(is_featured=True)[:8]

    cart_count = 0
    try:
        from orders.services.cart_service import get_cart_item_count

        cart_count = get_cart_item_count(request)
    except Exception:
        cart_count = 0

    wishlist_count = 0
    wishlist_product_ids = set()
    if request.user.is_authenticated:
        qs = WishlistItem.objects.filter(user=request.user).values_list("product_id", flat=True)
        wishlist_product_ids = set(qs)
        wishlist_count = len(wishlist_product_ids)

    free_shipping_text = (
        "Free shipping across India on orders above ₹1,499"
        if market == "IN"
        else "Free tracked shipping to Singapore on orders above S$80"
    )

    return {
        "active_currency": currency,
        "active_market": market,
        "sgd_rate": settings.SGD_EXCHANGE_RATE,
        "nav_categories": nav_categories,
        "cart_count": cart_count,
        "wishlist_count": wishlist_count,
        "wishlist_product_ids": wishlist_product_ids,
        "free_shipping_text": free_shipping_text,
    }
