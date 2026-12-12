import json
import logging
import secrets
from decimal import Decimal
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db import transaction
from django.http import HttpRequest, HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_POST

from accounts.models import Address, CustomerProfile
from catalog.models import Product, ProductVariant
from orders.forms import CheckoutAddressForm, ReturnCancellationForm
from orders.models import (
    CartItem,
    Coupon,
    Order,
    OrderItem,
    OrderStatusHistory,
    PaymentAttemptLog,
)
from orders.services.cart_service import (
    calculate_cart_summary,
    get_cart_item_count,
    get_or_create_cart,
)
from orders.services.razorpay_service import (
    COD_FEE_INR,
    COD_FREE_ABOVE_INR,
    COD_MAX_INR,
    COD_MIN_INR,
    NETBANKING_BANKS,
    compute_cod_fee_inr,
    compute_local_sim_signature,
    create_razorpay_order,
    is_razorpay_configured,
    mask_upi_vpa,
    to_gateway_amount_subunits,
    validate_cod_eligibility,
    validate_netbanking_bank,
    validate_upi_vpa,
    verify_payment_signature,
    verify_webhook_signature,
)

logger = logging.getLogger(__name__)


def _finalize_confirmed_order(order: Order, request: HttpRequest) -> None:
    """Deduct inventory, update coupon & referral wallet, clear cart, and send notifications."""
    for oi in order.items.select_related("product"):
        if oi.product and oi.product.stock >= oi.quantity:
            oi.product.stock -= oi.quantity
            oi.product.save(update_fields=["stock"])
    if order.coupon_code:
        c = Coupon.objects.filter(code=order.coupon_code).first()
        if c:
            c.times_used += 1
            c.save(update_fields=["times_used"])
    if order.referral_credit_used_inr > 0:
        profile, _ = CustomerProfile.objects.get_or_create(user=order.user)
        profile.referral_credit_inr = max(
            0, profile.referral_credit_inr - order.referral_credit_used_inr
        )
        profile.save(update_fields=["referral_credit_inr"])

    cart = get_or_create_cart(request)
    cart.items.all().delete()
    cart.coupon_code = ""
    cart.save(update_fields=["coupon_code"])

    try:
        from notifications.services.notification_service import send_order_and_payment_notifications

        base_url = request.build_absolute_uri("/").rstrip("/")
        send_order_and_payment_notifications(order, base_url=base_url)
    except Exception:
        pass


def cart_view(request: HttpRequest) -> HttpResponse:
    cart = get_or_create_cart(request)
    market = request.session.get("market", "IN")
    summary = calculate_cart_summary(cart, country=market, user=request.user)
    active_coupons = Coupon.objects.filter(is_active=True)[:4]
    return render(
        request,
        "orders/cart.html",
        {"cart": cart, "summary": summary, "active_coupons": active_coupons},
    )


@require_POST
def cart_add(request: HttpRequest, product_id: int) -> HttpResponse:
    product = get_object_or_404(Product, pk=product_id, is_active=True)
    cart = get_or_create_cart(request)
    variant_id = request.POST.get("variant_id")
    quantity = max(1, min(10, int(request.POST.get("quantity", 1) or 1)))

    variant = None
    if variant_id:
        variant = ProductVariant.objects.filter(pk=variant_id, product=product).first()
    if variant is None:
        variant = product.variants.first()

    item, created = CartItem.objects.get_or_create(
        cart=cart, product=product, variant=variant, defaults={"quantity": quantity}
    )
    if not created:
        item.quantity = min(10, item.quantity + quantity)
        item.save(update_fields=["quantity"])

    count = get_cart_item_count(request)
    if request.headers.get("X-Requested-With") == "XMLHttpRequest":
        return JsonResponse(
            {
                "ok": True,
                "cart_count": count,
                "message": f"{product.name} added to bag",
            }
        )
    messages.success(request, f"Added {product.name} to your shopping bag.")
    return redirect(request.META.get("HTTP_REFERER") or "orders:cart")


@require_POST
def cart_update(request: HttpRequest, item_id: int) -> HttpResponse:
    cart = get_or_create_cart(request)
    item = get_object_or_404(CartItem, pk=item_id, cart=cart)
    action = request.POST.get("action")
    if action == "remove":
        item.delete()
        messages.info(request, "Item removed from your bag.")
    else:
        qty = int(request.POST.get("quantity", item.quantity) or 1)
        if qty <= 0:
            item.delete()
        else:
            item.quantity = min(10, qty)
            item.save(update_fields=["quantity"])
    return redirect("orders:cart")


@require_POST
def apply_coupon(request: HttpRequest) -> HttpResponse:
    cart = get_or_create_cart(request)
    code = (request.POST.get("coupon_code") or "").strip().upper()
    if not code:
        cart.coupon_code = ""
        cart.save(update_fields=["coupon_code"])
        messages.info(request, "Coupon removed.")
        return redirect("orders:cart")

    coupon = Coupon.objects.filter(code__iexact=code).first()
    if not coupon or not coupon.is_currently_valid():
        messages.error(request, "Coupon code is invalid or expired.")
    else:
        cart.coupon_code = coupon.code
        cart.save(update_fields=["coupon_code"])
        messages.success(request, f"Coupon {coupon.code} applied!")
    return redirect("orders:cart")


@login_required
def checkout_view(request: HttpRequest) -> HttpResponse:
    cart = get_or_create_cart(request)
    market = request.session.get("market", "IN")
    currency = request.session.get("currency", "INR")
    addresses = Address.objects.filter(user=request.user)
    default_addr = addresses.filter(is_default=True).first() or addresses.first()

    use_referral = request.POST.get("use_referral_credit") == "on"
    selected_method = request.POST.get("payment_method", "UPI")
    summary = calculate_cart_summary(
        cart, country=market, user=request.user, use_referral_credit=use_referral, payment_method=selected_method
    )
    if not summary["items"]:
        messages.warning(request, "Your shopping bag is empty.")
        return redirect("catalog:product_list")

    initial = {}
    if default_addr:
        initial = {
            "shipping_full_name": default_addr.full_name,
            "shipping_phone": default_addr.phone,
            "shipping_address": f"{default_addr.address_line_1} {default_addr.address_line_2}".strip(),
            "shipping_city": default_addr.city,
            "shipping_state": default_addr.state,
            "shipping_postal_code": default_addr.postal_code,
            "shipping_country": default_addr.country,
            "payment_method": "UPI",
        }
    else:
        initial = {
            "shipping_full_name": f"{request.user.first_name} {request.user.last_name}".strip() or request.user.username,
            "shipping_country": market,
            "payment_method": "UPI",
        }

    form = CheckoutAddressForm(request.POST or None, initial=initial)

    if request.method == "POST" and form.is_valid():
        selected_country = form.cleaned_data["shipping_country"]
        use_referral = bool(form.cleaned_data.get("use_referral_credit"))
        payment_method = form.cleaned_data["payment_method"]
        summary = calculate_cart_summary(
            cart,
            country=selected_country,
            user=request.user,
            use_referral_credit=use_referral,
            payment_method=payment_method,
        )

        # Stock availability validation
        for item in summary["items"]:
            if item.quantity > item.product.stock:
                messages.error(
                    request,
                    f"Only {item.product.stock} unit(s) of '{item.product.name}' remain in stock.",
                )
                return redirect("orders:cart")

        # COD server-side eligibility validation
        if payment_method == "COD":
            cod_ok, cod_err = validate_cod_eligibility(
                selected_country,
                summary["net_subtotal_inr"],
                form.cleaned_data["shipping_phone"],
            )
            if not cod_ok:
                form.add_error("payment_method", cod_err)
                return render(
                    request,
                    "orders/checkout.html",
                    {
                        "form": form,
                        "summary": summary,
                        "addresses": addresses,
                        "cod_min": COD_MIN_INR,
                        "cod_max": COD_MAX_INR,
                        "cod_fee": COD_FEE_INR,
                        "cod_free_above": COD_FREE_ABOVE_INR,
                    },
                )

        channel_detail = ""
        if payment_method == "UPI" and form.cleaned_data.get("upi_id"):
            channel_detail = f"UPI ({mask_upi_vpa(form.cleaned_data['upi_id'])})"
        elif payment_method == "NETBANKING" and form.cleaned_data.get("netbanking_bank"):
            bank_code = form.cleaned_data["netbanking_bank"]
            channel_detail = f"Net Banking ({NETBANKING_BANKS.get(bank_code, bank_code)})"
        elif payment_method == "COD":
            channel_detail = "Cash on Delivery (India)"
        else:
            channel_detail = dict(Order.PAYMENT_METHOD_CHOICES).get(payment_method, payment_method)

        with transaction.atomic():
            order = Order.objects.create(
                user=request.user,
                status="Confirmed" if payment_method == "COD" else "Pending",
                payment_status="COD Pending" if payment_method == "COD" else "Pending",
                payment_method=payment_method,
                payment_channel_detail=channel_detail,
                shipping_full_name=form.cleaned_data["shipping_full_name"],
                shipping_phone=form.cleaned_data["shipping_phone"],
                shipping_address=form.cleaned_data["shipping_address"],
                shipping_city=form.cleaned_data["shipping_city"],
                shipping_state=form.cleaned_data["shipping_state"],
                shipping_postal_code=form.cleaned_data["shipping_postal_code"],
                shipping_country=selected_country,
                currency=currency,
                subtotal_inr=summary["subtotal_inr"],
                discount_inr=summary["discount_inr"],
                referral_credit_used_inr=summary["referral_credit_used_inr"],
                shipping_fee_inr=summary["shipping_fee_inr"],
                cod_fee_inr=summary["cod_fee_inr"],
                total_inr=summary["total_inr"],
                coupon_code=summary["coupon"].code if summary["coupon"] and summary["discount_inr"] > 0 else "",
                notes=form.cleaned_data.get("notes", ""),
            )
            for item in summary["items"]:
                OrderItem.objects.create(
                    order=order,
                    product=item.product,
                    product_name=item.product.name,
                    size=item.variant.size if item.variant else "Standard",
                    color_name=item.variant.color_name if item.variant else "",
                    quantity=item.quantity,
                    unit_price_inr=item.unit_price_inr,
                    line_total_inr=item.line_total_inr,
                )

            if payment_method == "COD":
                OrderStatusHistory.objects.create(
                    order=order,
                    status="Confirmed",
                    note="Cash on Delivery order confirmed. Pay upon delivery.",
                )
                PaymentAttemptLog.objects.create(
                    order=order,
                    gateway="COD",
                    payment_method="COD",
                    payment_channel="Cash on Delivery (India)",
                    status="COD_CONFIRMED",
                    amount_inr=order.total_inr,
                )
            else:
                OrderStatusHistory.objects.create(
                    order=order,
                    status="Pending",
                    note=f"Order created, awaiting Razorpay {order.get_payment_method_display()} payment.",
                )

        if payment_method == "COD":
            _finalize_confirmed_order(order, request)
            messages.success(
                request,
                f"COD Order {order.order_number} confirmed! Please keep ₹{order.total_inr} ready on delivery.",
            )
            return redirect("orders:order_detail", order_number=order.order_number)

        try:
            rzp = create_razorpay_order(order)
            order.razorpay_order_id = rzp["razorpay_order_id"]
            order.is_test_payment = rzp["mode"] != "razorpay_live"
            order.save(update_fields=["razorpay_order_id", "is_test_payment"])
            PaymentAttemptLog.objects.create(
                order=order,
                payment_method=order.payment_method,
                payment_channel=order.payment_channel_detail,
                razorpay_order_id=rzp["razorpay_order_id"],
                status="CREATED",
                amount_inr=order.total_inr,
            )
        except Exception as exc:
            logger.exception("Razorpay order creation failed for %s", order.order_number)
            order.payment_status = "Failed"
            order.save(update_fields=["payment_status"])
            PaymentAttemptLog.objects.create(
                order=order,
                payment_method=order.payment_method,
                status="FAILED",
                amount_inr=order.total_inr,
                error_reason=str(exc)[:500],
            )
            try:
                from notifications.models import AppErrorLog

                AppErrorLog.objects.create(
                    level="ERROR",
                    source="orders.checkout_view",
                    message=f"Razorpay order creation failed for {order.order_number}: {exc}",
                )
            except Exception:
                pass
            messages.error(
                request,
                f"Unable to initialize Razorpay payment ({exc}). If using a Singapore Razorpay key, switch store currency to S$ SGD or choose COD.",
            )
            return redirect("orders:checkout")

        return redirect("orders:payment_page", order_number=order.order_number)

    return render(
        request,
        "orders/checkout.html",
        {
            "form": form,
            "summary": summary,
            "addresses": addresses,
            "cod_min": COD_MIN_INR,
            "cod_max": COD_MAX_INR,
            "cod_fee": COD_FEE_INR,
            "cod_free_above": COD_FREE_ABOVE_INR,
        },
    )


@login_required
def payment_page(request: HttpRequest, order_number: str) -> HttpResponse:
    order = get_object_or_404(Order, order_number=order_number, user=request.user)
    if order.payment_status in {"Paid", "COD Pending"}:
        return redirect("orders:order_detail", order_number=order.order_number)

    rzp_configured = is_razorpay_configured()
    sim_payment_id = f"pay_sim_{secrets.token_hex(5)}"
    sim_signature = (
        compute_local_sim_signature(order.razorpay_order_id, sim_payment_id)
        if order.razorpay_order_id.startswith("order_sim_")
        else ""
    )

    amount_subunits, gateway_currency = to_gateway_amount_subunits(order.total_inr, order.currency)
    net_sub = max(Decimal("0.00"), order.subtotal_inr - order.discount_inr - order.referral_credit_used_inr)
    cod_eligible, cod_reason = validate_cod_eligibility(
        order.shipping_country, net_sub, order.shipping_phone
    )

    from django.conf import settings

    return render(
        request,
        "orders/payment.html",
        {
            "order": order,
            "razorpay_configured": rzp_configured,
            "razorpay_key_id": settings.RAZORPAY_KEY_ID if rzp_configured else "",
            "amount_subunits": amount_subunits,
            "gateway_currency": gateway_currency,
            "sim_payment_id": sim_payment_id,
            "sim_signature": sim_signature,
            "banks": NETBANKING_BANKS,
            "cod_eligible": cod_eligible,
            "cod_reason": cod_reason,
            "cod_fee_preview": compute_cod_fee_inr("COD", net_sub),
        },
    )


@login_required
@require_POST
def switch_payment_method(request: HttpRequest, order_number: str) -> HttpResponse:
    order = get_object_or_404(Order, order_number=order_number, user=request.user)
    if order.payment_status in {"Paid", "COD Pending"}:
        return redirect("orders:order_detail", order_number=order.order_number)

    new_method = request.POST.get("payment_method", "UPI")
    valid_methods = {k for k, _ in Order.PAYMENT_METHOD_CHOICES}
    if new_method not in valid_methods:
        messages.error(request, "Invalid payment method selected.")
        return redirect("orders:payment_page", order_number=order.order_number)

    net_sub = max(Decimal("0.00"), order.subtotal_inr - order.discount_inr - order.referral_credit_used_inr)

    if new_method == "COD":
        ok, err = validate_cod_eligibility(order.shipping_country, net_sub, order.shipping_phone)
        if not ok:
            messages.error(request, err)
            return redirect("orders:payment_page", order_number=order.order_number)

        with transaction.atomic():
            order.payment_method = "COD"
            order.payment_channel_detail = "Cash on Delivery (India)"
            order.cod_fee_inr = compute_cod_fee_inr("COD", net_sub)
            order.total_inr = (net_sub + order.shipping_fee_inr + order.cod_fee_inr).quantize(Decimal("0.01"))
            order.status = "Confirmed"
            order.payment_status = "COD Pending"
            order.save(
                update_fields=[
                    "payment_method",
                    "payment_channel_detail",
                    "cod_fee_inr",
                    "total_inr",
                    "status",
                    "payment_status",
                ]
            )
            OrderStatusHistory.objects.create(
                order=order, status="Confirmed", note="Switched to Cash on Delivery and confirmed."
            )
            PaymentAttemptLog.objects.create(
                order=order,
                gateway="COD",
                payment_method="COD",
                payment_channel="Cash on Delivery (India)",
                status="COD_CONFIRMED",
                amount_inr=order.total_inr,
            )
            _finalize_confirmed_order(order, request)
        messages.success(request, f"Order {order.order_number} confirmed with Cash on Delivery!")
        return redirect("orders:order_detail", order_number=order.order_number)

    # Switching among prepaid Razorpay methods (UPI, NETBANKING, CARD)
    order.payment_method = new_method
    order.cod_fee_inr = Decimal("0.00")
    order.total_inr = (net_sub + order.shipping_fee_inr).quantize(Decimal("0.01"))
    order.payment_channel_detail = dict(Order.PAYMENT_METHOD_CHOICES).get(new_method, new_method)
    order.save(update_fields=["payment_method", "cod_fee_inr", "total_inr", "payment_channel_detail"])
    messages.info(request, f"Payment method updated to {order.get_payment_method_display()}.")
    return redirect("orders:payment_page", order_number=order.order_number)


@login_required
@require_POST
def verify_payment(request: HttpRequest) -> HttpResponse:
    order_number = request.POST.get("order_number", "")
    rzp_order_id = request.POST.get("razorpay_order_id", "")
    rzp_payment_id = request.POST.get("razorpay_payment_id", "")
    rzp_signature = request.POST.get("razorpay_signature", "")
    submitted_method = request.POST.get("payment_method", "").strip().upper()
    upi_vpa = request.POST.get("upi_vpa", "").strip()
    bank_code = request.POST.get("bank_code", "").strip()

    order = get_object_or_404(Order, order_number=order_number, user=request.user)
    if order.payment_status == "Paid":
        return redirect("orders:order_detail", order_number=order.order_number)

    if submitted_method in {"UPI", "NETBANKING", "CARD"}:
        order.payment_method = submitted_method

    # Validate channel details in simulator / pre-submitted channel inputs
    channel_detail = order.payment_channel_detail
    if order.payment_method == "UPI" and upi_vpa:
        ok, res = validate_upi_vpa(upi_vpa)
        if not ok:
            PaymentAttemptLog.objects.create(
                order=order,
                payment_method="UPI",
                razorpay_order_id=rzp_order_id,
                status="FAILED",
                amount_inr=order.total_inr,
                error_reason=res,
            )
            messages.error(request, res)
            return redirect("orders:payment_page", order_number=order.order_number)
        channel_detail = f"UPI ({mask_upi_vpa(res)})"
    elif order.payment_method == "NETBANKING" and bank_code:
        ok, res = validate_netbanking_bank(bank_code)
        if not ok:
            PaymentAttemptLog.objects.create(
                order=order,
                payment_method="NETBANKING",
                razorpay_order_id=rzp_order_id,
                status="FAILED",
                amount_inr=order.total_inr,
                error_reason=res,
            )
            messages.error(request, res)
            return redirect("orders:payment_page", order_number=order.order_number)
        channel_detail = f"Net Banking ({res})"
    elif order.payment_method == "CARD":
        channel_detail = "Card / Wallet (Razorpay)"

    if order.razorpay_order_id != rzp_order_id or not verify_payment_signature(
        rzp_order_id, rzp_payment_id, rzp_signature
    ):
        order.payment_status = "Failed"
        order.save(update_fields=["payment_status"])
        PaymentAttemptLog.objects.create(
            order=order,
            payment_method=order.payment_method,
            payment_channel=channel_detail,
            razorpay_order_id=rzp_order_id,
            razorpay_payment_id=rzp_payment_id,
            status="FAILED",
            amount_inr=order.total_inr,
            error_reason="Signature verification failed",
        )
        messages.error(request, "Payment verification failed. No charge was confirmed.")
        return redirect("orders:payment_page", order_number=order.order_number)

    with transaction.atomic():
        order.payment_status = "Paid"
        order.status = "Confirmed"
        order.payment_channel_detail = channel_detail
        order.razorpay_payment_id = rzp_payment_id
        order.razorpay_signature = rzp_signature
        order.save(
            update_fields=[
                "payment_status",
                "status",
                "payment_method",
                "payment_channel_detail",
                "razorpay_payment_id",
                "razorpay_signature",
            ]
        )
        OrderStatusHistory.objects.create(
            order=order,
            status="Confirmed",
            note=f"Payment verified via {channel_detail or order.payment_method} ({rzp_payment_id}).",
        )
        PaymentAttemptLog.objects.create(
            order=order,
            payment_method=order.payment_method,
            payment_channel=channel_detail,
            razorpay_order_id=rzp_order_id,
            razorpay_payment_id=rzp_payment_id,
            status="VERIFIED",
            amount_inr=order.total_inr,
        )
        _finalize_confirmed_order(order, request)

    messages.success(
        request,
        f"Payment confirmed via {channel_detail or order.payment_method}! Order {order.order_number} is now Confirmed.",
    )
    return redirect("orders:order_detail", order_number=order.order_number)


@login_required
@require_POST
def payment_failed(request: HttpRequest) -> JsonResponse:
    order_number = request.POST.get("order_number", "")
    reason = request.POST.get("reason", "Payment cancelled or declined by user")
    order = Order.objects.filter(order_number=order_number, user=request.user).first()
    if not order:
        return JsonResponse({"ok": False}, status=404)
    order.payment_status = "Failed"
    order.save(update_fields=["payment_status"])
    PaymentAttemptLog.objects.create(
        order=order,
        payment_method=order.payment_method,
        payment_channel=order.payment_channel_detail,
        razorpay_order_id=order.razorpay_order_id,
        status="FAILED",
        amount_inr=order.total_inr,
        error_reason=reason[:500],
    )
    return JsonResponse({"ok": True, "redirect": f"/orders/payment/{order.order_number}/"})


@csrf_exempt
@require_POST
def razorpay_webhook(request: HttpRequest) -> HttpResponse:
    signature = request.META.get("HTTP_X_RAZORPAY_SIGNATURE", "")
    if not verify_webhook_signature(request.body, signature):
        return JsonResponse({"ok": False, "error": "Invalid webhook signature"}, status=400)

    try:
        payload = json.loads(request.body.decode("utf-8"))
        event = payload.get("event", "")
        payment_entity = payload.get("payload", {}).get("payment", {}).get("entity", {})
        rzp_order_id = payment_entity.get("order_id", "")
        rzp_payment_id = payment_entity.get("id", "")
        rzp_method = (payment_entity.get("method") or "").upper()
        channel_info = ""
        if rzp_method == "UPI":
            channel_info = f"UPI ({mask_upi_vpa(payment_entity.get('vpa', ''))})" if payment_entity.get("vpa") else "UPI"
        elif rzp_method == "NETBANKING":
            bank = payment_entity.get("bank", "")
            channel_info = f"Net Banking ({NETBANKING_BANKS.get(bank, bank)})" if bank else "Net Banking"
        elif rzp_method == "CARD":
            channel_info = "Card (Razorpay)"

        order = Order.objects.filter(razorpay_order_id=rzp_order_id).first()
        if order:
            if event == "payment.captured" and order.payment_status != "Paid":
                order.payment_status = "Paid"
                order.status = "Confirmed"
                order.razorpay_payment_id = rzp_payment_id
                if rzp_method in {"UPI", "NETBANKING", "CARD"}:
                    order.payment_method = rzp_method
                if channel_info:
                    order.payment_channel_detail = channel_info
                order.save(
                    update_fields=[
                        "payment_status",
                        "status",
                        "razorpay_payment_id",
                        "payment_method",
                        "payment_channel_detail",
                    ]
                )
                OrderStatusHistory.objects.create(
                    order=order, status="Confirmed", note="Confirmed via Razorpay webhook."
                )
                PaymentAttemptLog.objects.create(
                    order=order,
                    payment_method=order.payment_method,
                    payment_channel=order.payment_channel_detail,
                    razorpay_order_id=rzp_order_id,
                    razorpay_payment_id=rzp_payment_id,
                    status="WEBHOOK_VERIFIED",
                    amount_inr=order.total_inr,
                )
                try:
                    from notifications.services.notification_service import send_order_and_payment_notifications

                    base_url = request.build_absolute_uri("/").rstrip("/")
                    send_order_and_payment_notifications(order, base_url=base_url)
                except Exception:
                    pass
            elif event == "payment.failed":
                order.payment_status = "Failed"
                order.save(update_fields=["payment_status"])
                PaymentAttemptLog.objects.create(
                    order=order,
                    payment_method=order.payment_method,
                    razorpay_order_id=rzp_order_id,
                    razorpay_payment_id=rzp_payment_id,
                    status="FAILED",
                    amount_inr=order.total_inr,
                    error_reason=payment_entity.get("error_description", "Webhook payment.failed"),
                )
    except Exception as exc:
        logger.exception("Webhook error: %s", exc)
        return JsonResponse({"ok": False}, status=500)

    return JsonResponse({"ok": True})


@login_required
def order_history(request: HttpRequest) -> HttpResponse:
    orders = Order.objects.filter(user=request.user).prefetch_related("items")
    return render(request, "orders/order_history.html", {"orders": orders})


@login_required
def order_detail(request: HttpRequest, order_number: str) -> HttpResponse:
    order = get_object_or_404(
        Order.objects.prefetch_related("items", "status_history", "return_requests"),
        order_number=order_number,
        user=request.user,
    )
    rc_form = ReturnCancellationForm()
    return render(request, "orders/order_detail.html", {"order": order, "rc_form": rc_form})


@login_required
@require_POST
def request_return_or_cancel(request: HttpRequest, order_number: str) -> HttpResponse:
    order = get_object_or_404(Order, order_number=order_number, user=request.user)
    form = ReturnCancellationForm(request.POST)
    if form.is_valid():
        req = form.save(commit=False)
        req.order = order
        req.user = request.user
        if req.request_type == "Cancel" and order.status in {"Pending", "Confirmed", "Packed"}:
            req.status = "Approved"
            order.status = "Cancelled"
            order.save(update_fields=["status"])
            OrderStatusHistory.objects.create(
                order=order, status="Cancelled", note=f"Cancelled by customer: {req.reason[:120]}"
            )
            messages.success(request, f"Order {order.order_number} has been cancelled.")
        elif req.request_type == "Return" and order.status == "Delivered":
            order.status = "Return Requested"
            order.save(update_fields=["status"])
            OrderStatusHistory.objects.create(
                order=order, status="Return Requested", note="Customer submitted return request."
            )
            messages.success(request, "Return request submitted! Our team will review it within 24 hours.")
        else:
            messages.error(request, "This order is not eligible for the selected action at its current stage.")
            return redirect("orders:order_detail", order_number=order.order_number)
        req.save()
        try:
            from notifications.services.notification_service import send_return_cancel_notifications

            send_return_cancel_notifications(order, req)
        except Exception:
            pass
    return redirect("orders:order_detail", order_number=order.order_number)
