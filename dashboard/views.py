import csv
import os
import sys
import time
import django
from django.conf import settings
from django.contrib import messages
from django.contrib.admin.views.decorators import staff_member_required
from django.contrib.auth.models import User
from django.db import connection
from django.db.models import Count, Sum
from django.http import HttpRequest, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST
from PIL import Image

from bookings.models import CustomBlouseBooking
from catalog.models import Category, Product, ProductImage, ProductVariant
from dashboard.forms import StaffCouponForm, StaffProductForm, StaffVariantForm
from notifications.models import AppErrorLog, NotificationLog
from notifications.services.notification_service import (
    send_promotional_announcement,
    send_shipping_notifications,
)
from orders.models import Coupon, Order, OrderStatusHistory, PaymentAttemptLog
from orders.services.razorpay_service import is_razorpay_configured, is_test_key_mode


@staff_member_required
def staff_overview(request: HttpRequest) -> HttpResponse:
    paid_orders = Order.objects.filter(payment_status="Paid")
    total_revenue = paid_orders.aggregate(total=Sum("total_inr"))["total"] or 0
    total_orders = Order.objects.count()
    pending_bookings = CustomBlouseBooking.objects.filter(
        status__in=["Quotation Requested", "Quoted", "Confirmed", "Embroidery In Progress", "Stitching"]
    ).count()
    low_stock_products = Product.objects.filter(stock__lte=5, is_active=True)[:10]
    recent_orders = Order.objects.select_related("user")[:8]
    recent_bookings = CustomBlouseBooking.objects.select_related("user")[:6]
    market_breakdown = (
        paid_orders.values("shipping_country")
        .annotate(order_count=Count("id"), revenue=Sum("total_inr"))
        .order_by("shipping_country")
    )
    return render(
        request,
        "dashboard/overview.html",
        {
            "total_revenue": total_revenue,
            "total_orders": total_orders,
            "paid_orders_count": paid_orders.count(),
            "pending_bookings": pending_bookings,
            "total_customers": User.objects.filter(is_staff=False).count(),
            "low_stock_products": low_stock_products,
            "recent_orders": recent_orders,
            "recent_bookings": recent_bookings,
            "market_breakdown": market_breakdown,
        },
    )


@staff_member_required
def staff_products(request: HttpRequest) -> HttpResponse:
    products = Product.objects.select_related("category").prefetch_related("images", "variants")
    return render(request, "dashboard/products.html", {"products": products})


def _handle_multiple_images(product: Product, files) -> int:
    saved = 0
    has_primary = product.images.filter(is_primary=True).exists()
    for idx, f in enumerate(files):
        ext = os.path.splitext(f.name)[1].lower()
        if ext not in settings.ALLOWED_IMAGE_EXTENSIONS or f.size > settings.MAX_UPLOAD_IMAGE_BYTES:
            continue
        try:
            pil_img = Image.open(f)
            pil_img.verify()
            f.seek(0)
            ProductImage.objects.create(
                product=product,
                image=f,
                alt_text=product.name,
                is_primary=(not has_primary and idx == 0),
                display_order=idx,
            )
            saved += 1
        except Exception:
            continue
    return saved


@staff_member_required
def staff_product_create(request: HttpRequest) -> HttpResponse:
    form = StaffProductForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        product = form.save()
        images = request.FILES.getlist("product_images")
        count = _handle_multiple_images(product, images)
        # Ensure at least one default variant exists
        if not product.variants.exists():
            ProductVariant.objects.create(product=product, size="Free Size", color_name="Royal Maroon", color_hex="#6B0F2B", stock=product.stock)
        messages.success(request, f"Product '{product.name}' created with {count} image(s).")
        return redirect("dashboard:products")
    return render(request, "dashboard/product_form.html", {"form": form, "mode": "Create"})


@staff_member_required
def staff_product_edit(request: HttpRequest, pk: int) -> HttpResponse:
    product = get_object_or_404(Product, pk=pk)
    form = StaffProductForm(request.POST or None, instance=product)
    variant_form = StaffVariantForm()

    if request.method == "POST":
        if request.POST.get("action") == "add_variant":
            variant_form = StaffVariantForm(request.POST)
            if variant_form.is_valid():
                v = variant_form.save(commit=False)
                v.product = product
                v.save()
                messages.success(request, "Variant added.")
                return redirect("dashboard:product_edit", pk=product.pk)
        elif form.is_valid():
            product = form.save()
            images = request.FILES.getlist("product_images")
            if images:
                _handle_multiple_images(product, images)
            messages.success(request, f"Product '{product.name}' updated.")
            return redirect("dashboard:products")

    return render(
        request,
        "dashboard/product_form.html",
        {"form": form, "product": product, "variant_form": variant_form, "mode": "Edit"},
    )


@staff_member_required
@require_POST
def staff_product_delete(request: HttpRequest, pk: int) -> HttpResponse:
    product = get_object_or_404(Product, pk=pk)
    product.is_active = False
    product.save(update_fields=["is_active"])
    messages.info(request, f"Product '{product.name}' archived (inactive).")
    return redirect("dashboard:products")


@staff_member_required
def staff_orders(request: HttpRequest) -> HttpResponse:
    orders = Order.objects.select_related("user").prefetch_related("items")
    status_filter = request.GET.get("status", "")
    if status_filter:
        orders = orders.filter(status=status_filter)
    return render(request, "dashboard/orders.html", {"orders": orders, "status_filter": status_filter})


@staff_member_required
@require_POST
def staff_order_update(request: HttpRequest, pk: int) -> HttpResponse:
    order = get_object_or_404(Order, pk=pk)
    new_status = request.POST.get("status", order.status)
    courier = request.POST.get("courier_name", "").strip()
    tracking = request.POST.get("tracking_number", "").strip()
    old_status = order.status

    order.status = new_status
    order.courier_name = courier
    order.tracking_number = tracking
    order.save(update_fields=["status", "courier_name", "tracking_number"])

    if new_status != old_status:
        OrderStatusHistory.objects.create(
            order=order,
            status=new_status,
            note=f"Updated by staff ({request.user.username}). Tracking: {tracking or 'N/A'}",
        )
        if new_status in {"Shipped", "Delivered"}:
            send_shipping_notifications(order)

    messages.success(request, f"Order {order.order_number} updated to {new_status}.")
    return redirect("dashboard:orders")


@staff_member_required
def staff_bookings(request: HttpRequest) -> HttpResponse:
    bookings = CustomBlouseBooking.objects.select_related("user", "design_template")
    return render(request, "dashboard/bookings.html", {"bookings": bookings})


@staff_member_required
@require_POST
def staff_booking_update(request: HttpRequest, pk: int) -> HttpResponse:
    booking = get_object_or_404(CustomBlouseBooking, pk=pk)
    booking.status = request.POST.get("status", booking.status)
    quoted_price = request.POST.get("quoted_price_inr", "").strip()
    if quoted_price:
        booking.quoted_price_inr = quoted_price
    booking.staff_notes = request.POST.get("staff_notes", booking.staff_notes)
    booking.save()
    messages.success(request, f"Booking {booking.booking_code} updated.")
    return redirect("dashboard:bookings")


@staff_member_required
def staff_customers(request: HttpRequest) -> HttpResponse:
    customers = User.objects.filter(is_staff=False).select_related("profile").annotate(
        order_count=Count("orders")
    )
    return render(request, "dashboard/customers.html", {"customers": customers})


@staff_member_required
def staff_promotions(request: HttpRequest) -> HttpResponse:
    coupons = Coupon.objects.all().order_by("-id")
    coupon_form = StaffCouponForm(request.POST or None)
    if request.method == "POST":
        action = request.POST.get("action")
        if action == "create_coupon" and coupon_form.is_valid():
            c = coupon_form.save(commit=False)
            c.code = c.code.upper().strip()
            c.save()
            messages.success(request, f"Coupon {c.code} created.")
            return redirect("dashboard:promotions")
        if action == "send_blast":
            subject = request.POST.get("subject", "").strip()
            body = request.POST.get("body", "").strip()
            event_type = request.POST.get("event_type", "new_collection_announcement")
            if subject and body:
                res = send_promotional_announcement(subject, body, event_type=event_type)
                messages.success(
                    request,
                    f"Announcement processed for consented recipients: {res['emails_processed']} email(s), {res['sms_processed']} SMS.",
                )
            else:
                messages.error(request, "Please provide both subject and message body.")
            return redirect("dashboard:promotions")

    return render(request, "dashboard/promotions.html", {"coupons": coupons, "coupon_form": coupon_form})


@staff_member_required
def staff_notifications_payments(request: HttpRequest) -> HttpResponse:
    payment_logs = PaymentAttemptLog.objects.select_related("order")[:50]
    notification_logs = NotificationLog.objects.all()[:60]
    return render(
        request,
        "dashboard/notifications_payments.html",
        {"payment_logs": payment_logs, "notification_logs": notification_logs},
    )


@staff_member_required
def staff_export_csv(request: HttpRequest, report_type: str) -> HttpResponse:
    response = HttpResponse(content_type="text/csv")
    if report_type == "orders":
        response["Content-Disposition"] = 'attachment; filename="aari_orders_report.csv"'
        writer = csv.writer(response)
        writer.writerow(["Order Number", "Customer", "Country", "Status", "Payment Status", "Subtotal INR", "Discount INR", "Shipping INR", "Total INR", "Created At"])
        for o in Order.objects.select_related("user"):
            writer.writerow([o.order_number, o.user.email, o.shipping_country, o.status, o.payment_status, o.subtotal_inr, o.discount_inr, o.shipping_fee_inr, o.total_inr, o.created_at.isoformat()])
    elif report_type == "products":
        response["Content-Disposition"] = 'attachment; filename="aari_products_inventory.csv"'
        writer = csv.writer(response)
        writer.writerow(["SKU", "Name", "Category", "Price INR", "Discount %", "Stock", "Tier", "Active"])
        for p in Product.objects.select_related("category"):
            writer.writerow([p.sku, p.name, p.category.name, p.price_inr, p.discount_percent, p.stock, p.collection_tier, p.is_active])
    else:
        response["Content-Disposition"] = 'attachment; filename="aari_sales_summary.csv"'
        writer = csv.writer(response)
        writer.writerow(["Market", "Paid Orders", "Revenue INR"])
        rows = Order.objects.filter(payment_status="Paid").values("shipping_country").annotate(cnt=Count("id"), rev=Sum("total_inr"))
        for r in rows:
            writer.writerow([r["shipping_country"], r["cnt"], r["rev"] or 0])
    return response


@staff_member_required
def debug_support_dashboard(request: HttpRequest) -> HttpResponse:
    """
    Protected staff-only diagnostic page.
    Never exposes raw secrets, API keys, passwords, or full customer PII.
    """
    db_ok = True
    db_latency_ms = 0.0
    db_error = ""
    try:
        t0 = time.perf_counter()
        with connection.cursor() as cursor:
            cursor.execute("SELECT 1")
            cursor.fetchone()
        db_latency_ms = round((time.perf_counter() - t0) * 1000, 2)
    except Exception as exc:
        db_ok = False
        db_error = str(exc)

    media_writable = os.access(settings.MEDIA_ROOT, os.W_OK) if os.path.exists(settings.MEDIA_ROOT) else False

    health = {
        "django_version": django.get_version(),
        "python_version": sys.version.split()[0],
        "debug_mode": settings.DEBUG,
        "db_engine": "SQLite3",
        "db_ok": db_ok,
        "db_latency_ms": db_latency_ms,
        "db_error": db_error,
        "media_writable": media_writable,
        "razorpay_configured": is_razorpay_configured(),
        "razorpay_mode": "Test Mode" if is_test_key_mode() else "Live Mode",
        "email_backend": (
            f"HTTPS API ({settings.EMAIL_API_PROVIDER})"
            if settings.EMAIL_API_PROVIDER and settings.EMAIL_API_KEY
            else settings.EMAIL_BACKEND.split(".")[-1]
        ),
        "smtp_configured": bool(settings.EMAIL_HOST) or bool(settings.EMAIL_API_PROVIDER and settings.EMAIL_API_KEY),
        "sms_provider": settings.SMS_PROVIDER,
        "studio_email_configured": bool(settings.STUDIO_EMAIL),
        "studio_phone_configured": bool(settings.STUDIO_PHONE),
    }

    counts = {
        "products": Product.objects.count(),
        "categories": Category.objects.count(),
        "orders": Order.objects.count(),
        "bookings": CustomBlouseBooking.objects.count(),
        "users": User.objects.count(),
    }

    error_logs = AppErrorLog.objects.all()[:30]
    failed_payments = PaymentAttemptLog.objects.filter(status="FAILED").select_related("order")[:25]
    failed_notifications = NotificationLog.objects.filter(status="FAILED")[:25]
    order_errors = Order.objects.filter(payment_status="Failed").select_related("user")[:20]

    return render(
        request,
        "dashboard/debug_support.html",
        {
            "health": health,
            "counts": counts,
            "error_logs": error_logs,
            "failed_payments": failed_payments,
            "failed_notifications": failed_notifications,
            "order_errors": order_errors,
        },
    )
