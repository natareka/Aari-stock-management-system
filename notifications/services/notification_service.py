import html
import logging
import re
from email.utils import parseaddr
import requests
from django.conf import settings
from django.contrib.auth.models import User
from django.core.mail import EmailMultiAlternatives

from accounts.models import CustomerProfile
from catalog.models import NewsletterSubscriber
from notifications.models import AppErrorLog, NotificationLog

logger = logging.getLogger(__name__)


def _mask_recipient(value: str) -> str:
    if not value:
        return ""
    if "@" in value:
        local, domain = value.split("@", 1)
        return f"{local[:2]}***@{domain}"
    if len(value) > 4:
        return f"***{value[-4:]}"
    return "***"


def _resolve_base_url(base_url: str = "") -> str:
    candidate = (base_url or getattr(settings, "SITE_BASE_URL", "") or "").strip().rstrip("/")
    return candidate


def _abs_media_url(image_field, base_url: str) -> str:
    if not image_field:
        return ""
    try:
        rel_url = image_field.url
    except Exception:
        return ""
    if rel_url.startswith("http://") or rel_url.startswith("https://"):
        return rel_url
    if base_url:
        return f"{base_url}{rel_url}"
    return rel_url


def _get_owner_and_staff_recipients() -> tuple[list[str], list[str]]:
    """Collect deduplicated emails and phone numbers for shop owner + all active staff users."""
    emails: list[str] = []
    seen_emails: set[str] = set()

    def add_email(raw: str):
        e = (raw or "").strip()
        if e and e.lower() not in seen_emails:
            seen_emails.add(e.lower())
            emails.append(e)

    phones: list[str] = []
    seen_phones: set[str] = set()

    def add_phone(raw: str):
        p = (raw or "").strip()
        digits = re.sub(r"\D", "", p)
        if p and digits and digits not in seen_phones:
            seen_phones.add(digits)
            phones.append(p)

    add_email(getattr(settings, "STUDIO_EMAIL", ""))
    for extra_email in getattr(settings, "STAFF_ALERT_EMAILS", []):
        add_email(extra_email)

    add_phone(getattr(settings, "STUDIO_PHONE", ""))
    for extra_phone in getattr(settings, "STAFF_ALERT_PHONES", []):
        add_phone(extra_phone)

    staff_users = User.objects.filter(is_staff=True, is_active=True).select_related("profile")
    for staff in staff_users:
        add_email(staff.email)
        prof = getattr(staff, "profile", None)
        if prof and prof.phone:
            add_phone(prof.phone)

    return emails, phones


def _build_order_email_html(order, base_url: str = "", is_owner: bool = False) -> str:
    resolved_base = _resolve_base_url(base_url)
    method_label = html.escape(str(order.payment_channel_detail or order.payment_method))
    payment_ref = html.escape(str(order.razorpay_payment_id or "Pay on Delivery (COD)"))
    heading = (
        f"New Customer Order Received: {html.escape(order.order_number)}"
        if is_owner
        else f"Order Confirmed: {html.escape(order.order_number)}"
    )
    intro = (
        f"Customer <strong>{html.escape(order.shipping_full_name)}</strong> ({html.escape(order.user.email or '-')}) placed a new order."
        if is_owner
        else f"Namaste <strong>{html.escape(order.shipping_full_name)}</strong>, thank you for shopping with Aari Fashion World!"
    )

    item_rows = []
    for oi in order.items.select_related("product").prefetch_related("product__images"):
        img_url = ""
        if oi.product and oi.product.primary_image:
            img_url = _abs_media_url(oi.product.primary_image.image, resolved_base)
        img_cell = (
            f'<img src="{html.escape(img_url)}" alt="{html.escape(oi.product_name)}" '
            f'width="68" height="84" style="border-radius:8px;object-fit:cover;border:1px solid #e9dcd2;display:block;">'
            if img_url
            else '<div style="width:68px;height:84px;border-radius:8px;background:#6B0F2B;color:#F6E29C;'
                 'font-size:11px;font-weight:700;text-align:center;line-height:84px;">AARI</div>'
        )
        variant_parts = [p for p in (oi.size, oi.color_name) if p]
        variant_txt = html.escape(" • ".join(variant_parts)) if variant_parts else "Standard"
        item_rows.append(
            f"""
            <tr>
              <td style="padding:12px 8px;border-bottom:1px solid #f0e4da;width:78px;">{img_cell}</td>
              <td style="padding:12px 8px;border-bottom:1px solid #f0e4da;vertical-align:top;">
                <div style="font-weight:700;color:#48071B;font-size:14px;">{html.escape(oi.product_name)}</div>
                <div style="color:#6d5960;font-size:12px;margin-top:4px;">{variant_txt} &times; {oi.quantity}</div>
              </td>
              <td style="padding:12px 8px;border-bottom:1px solid #f0e4da;text-align:right;font-weight:700;color:#231419;vertical-align:top;">
                ₹{oi.line_total_inr}
              </td>
            </tr>
            """
        )

    track_path = f"/staff-dashboard/orders/" if is_owner else f"/orders/track/{order.order_number}/"
    cta_url = f"{resolved_base}{track_path}" if resolved_base else track_path
    cta_label = "Open Staff Order Panel" if is_owner else "Track Your Order"

    discount_row = (
        f'<tr><td style="color:#1b7f4b;">Discount ({html.escape(order.coupon_code)})</td><td style="text-align:right;color:#1b7f4b;">-₹{order.discount_inr}</td></tr>'
        if order.discount_inr > 0
        else ""
    )
    cod_row = (
        f'<tr><td>COD Handling Fee</td><td style="text-align:right;">₹{order.cod_fee_inr}</td></tr>'
        if getattr(order, "cod_fee_inr", 0) > 0
        else ""
    )

    return f"""
    <div style="font-family:'Segoe UI',Arial,sans-serif;background:#fffaf5;padding:24px;color:#231419;">
      <div style="max-width:620px;margin:0 auto;background:#ffffff;border:1px solid #e9dcd2;border-radius:14px;overflow:hidden;">
        <div style="background:linear-gradient(135deg,#6B0F2B,#48071B);padding:22px 24px;border-bottom:3px solid #D4AF37;">
          <div style="color:#F6E29C;font-size:12px;letter-spacing:1.5px;text-transform:uppercase;font-weight:700;">Aari Fashion World</div>
          <h2 style="margin:6px 0 0;color:#ffffff;font-size:20px;">{heading}</h2>
        </div>
        <div style="padding:22px 24px;">
          <p style="margin:0 0 14px;font-size:14px;line-height:1.5;">{intro}</p>
          <div style="background:#f8f1eb;border-radius:10px;padding:12px 14px;font-size:13px;margin-bottom:16px;">
            <div><strong>Order #:</strong> {html.escape(order.order_number)}</div>
            <div><strong>Payment Method:</strong> {method_label} ({html.escape(order.payment_status)} — {payment_ref})</div>
            <div><strong>Order Status:</strong> {html.escape(order.status)}</div>
          </div>

          <table width="100%" cellspacing="0" cellpadding="0" style="border-collapse:collapse;">
            {''.join(item_rows)}
          </table>

          <table width="100%" cellspacing="0" cellpadding="4" style="margin-top:14px;font-size:13px;">
            <tr><td>Subtotal</td><td style="text-align:right;">₹{order.subtotal_inr}</td></tr>
            {discount_row}
            <tr><td>Shipping ({html.escape(order.shipping_country)})</td><td style="text-align:right;">₹{order.shipping_fee_inr}</td></tr>
            {cod_row}
            <tr style="font-size:16px;font-weight:800;color:#48071B;">
              <td style="padding-top:8px;border-top:1px solid #e9dcd2;">Total</td>
              <td style="padding-top:8px;border-top:1px solid #e9dcd2;text-align:right;">₹{order.total_inr}</td>
            </tr>
          </table>

          <div style="margin-top:18px;padding:12px 14px;background:#fffaf0;border:1px solid #f6e29c;border-radius:10px;font-size:13px;">
            <strong>Delivery Address:</strong><br>
            {html.escape(order.shipping_full_name)} ({html.escape(order.shipping_phone)})<br>
            {html.escape(order.shipping_address)}, {html.escape(order.shipping_city)}, {html.escape(order.shipping_state)} {html.escape(order.shipping_postal_code)} ({html.escape(order.shipping_country)})
          </div>

          <div style="margin-top:20px;text-align:center;">
            <a href="{html.escape(cta_url)}" style="display:inline-block;background:#6B0F2B;color:#F6E29C;text-decoration:none;font-weight:700;padding:11px 22px;border-radius:8px;border:1px solid #D4AF37;">{cta_label}</a>
          </div>
        </div>
      </div>
    </div>
    """


def _build_booking_email_html(booking, base_url: str = "", is_owner: bool = False) -> str:
    resolved_base = _resolve_base_url(base_url)
    img_url = ""
    if booking.reference_image:
        img_url = _abs_media_url(booking.reference_image, resolved_base)
    elif booking.design_template and booking.design_template.preview_image:
        img_url = _abs_media_url(booking.design_template.preview_image, resolved_base)

    img_block = (
        f'<div style="margin:12px 0;"><img src="{html.escape(img_url)}" alt="Custom Blouse Reference" '
        f'style="max-width:220px;border-radius:10px;border:1px solid #e9dcd2;"></div>'
        if img_url
        else ""
    )
    heading = (
        f"New Custom Blouse Booking: {html.escape(booking.booking_code)}"
        if is_owner
        else f"Custom Blouse Booking Received: {html.escape(booking.booking_code)}"
    )
    return f"""
    <div style="font-family:'Segoe UI',Arial,sans-serif;background:#fffaf5;padding:24px;color:#231419;">
      <div style="max-width:600px;margin:0 auto;background:#ffffff;border:1px solid #e9dcd2;border-radius:14px;overflow:hidden;">
        <div style="background:linear-gradient(135deg,#6B0F2B,#48071B);padding:20px 24px;border-bottom:3px solid #D4AF37;">
          <div style="color:#F6E29C;font-size:12px;letter-spacing:1.5px;text-transform:uppercase;font-weight:700;">Aari Fashion World — Custom Studio</div>
          <h2 style="margin:6px 0 0;color:#ffffff;font-size:19px;">{heading}</h2>
        </div>
        <div style="padding:22px 24px;font-size:14px;">
          <p><strong>Customer:</strong> {html.escape(booking.user.first_name or booking.user.username)} ({html.escape(booking.user.email or '-')})</p>
          <p><strong>Fabric:</strong> {html.escape(booking.fabric)} &bull; <strong>Sleeve:</strong> {html.escape(booking.sleeve_pattern)}</p>
          <p><strong>Measurements:</strong> Bust {booking.bust_in}&quot;, Waist {booking.waist_in}&quot;, Shoulder {booking.shoulder_in}&quot;, Length {booking.blouse_length_in}&quot;</p>
          <p><strong>Status:</strong> {html.escape(booking.status)}</p>
          {img_block}
        </div>
      </div>
    </div>
    """


def _send_via_https_email_api(
    recipient: str, subject: str, body_text: str, html_body: str = ""
) -> str | None:
    provider = getattr(settings, "EMAIL_API_PROVIDER", "").strip().lower()
    api_key = getattr(settings, "EMAIL_API_KEY", "").strip()
    if not provider or not api_key:
        return None

    sender_name, sender_email = parseaddr(settings.DEFAULT_FROM_EMAIL)
    if not sender_email:
        sender_email = settings.EMAIL_HOST_USER or "noreply@aarifashionworld.example"

    if provider == "brevo":
        payload = {
            "sender": {"name": sender_name or "Aari Fashion World", "email": sender_email},
            "to": [{"email": recipient}],
            "subject": subject,
            "textContent": body_text,
        }
        if html_body:
            payload["htmlContent"] = html_body
        resp = requests.post(
            "https://api.brevo.com/v3/smtp/email",
            headers={"api-key": api_key, "Content-Type": "application/json"},
            json=payload,
            timeout=10,
        )
        resp.raise_for_status()
        return f"Brevo HTTPS API HTTP {resp.status_code}"

    if provider == "resend":
        payload = {
            "from": settings.DEFAULT_FROM_EMAIL,
            "to": [recipient],
            "subject": subject,
            "text": body_text,
        }
        if html_body:
            payload["html"] = html_body
        resp = requests.post(
            "https://api.resend.com/emails",
            headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
            json=payload,
            timeout=10,
        )
        resp.raise_for_status()
        return f"Resend HTTPS API HTTP {resp.status_code}"

    raise RuntimeError(f"Unsupported EMAIL_API_PROVIDER: {provider}")


def send_email_notification(
    recipient: str,
    event_type: str,
    subject: str,
    body_text: str,
    html_body: str = "",
) -> NotificationLog:
    if not recipient:
        return NotificationLog.objects.create(
            channel="EMAIL",
            recipient="(none)",
            event_type=event_type,
            subject=subject,
            status="SKIPPED",
            error_message="Missing recipient email",
        )

    is_smtp = settings.EMAIL_BACKEND == "django.core.mail.backends.smtp.EmailBackend" and bool(settings.EMAIL_HOST)
    try:
        api_resp = _send_via_https_email_api(recipient, subject, body_text, html_body=html_body)
        if api_resp:
            return NotificationLog.objects.create(
                channel="EMAIL",
                recipient=_mask_recipient(recipient),
                event_type=event_type,
                subject=subject[:200],
                message_preview=body_text[:280],
                status="SENT",
                provider_response=api_resp,
            )

        msg = EmailMultiAlternatives(
            subject=subject,
            body=body_text,
            from_email=settings.DEFAULT_FROM_EMAIL,
            to=[recipient],
        )
        if html_body:
            msg.attach_alternative(html_body, "text/html")
        msg.send(fail_silently=False)
        return NotificationLog.objects.create(
            channel="EMAIL",
            recipient=_mask_recipient(recipient),
            event_type=event_type,
            subject=subject[:200],
            message_preview=body_text[:280],
            status="SENT" if is_smtp else "SIMULATED",
            provider_response="SMTP delivered" if is_smtp else "Logged via Django console backend",
        )
    except Exception as exc:
        logger.exception("Email send failure (%s)", event_type)
        AppErrorLog.objects.create(
            level="ERROR",
            source="notifications.send_email_notification",
            message=f"Failed {event_type} email: {exc}",
        )
        return NotificationLog.objects.create(
            channel="EMAIL",
            recipient=_mask_recipient(recipient),
            event_type=event_type,
            subject=subject[:200],
            message_preview=body_text[:280],
            status="FAILED",
            error_message=str(exc)[:400],
        )


def send_sms_notification(phone: str, event_type: str, message: str) -> NotificationLog:
    if not phone:
        return NotificationLog.objects.create(
            channel="SMS",
            recipient="(none)",
            event_type=event_type,
            message_preview=message[:280],
            status="SKIPPED",
            error_message="Missing phone number",
        )

    provider = settings.SMS_PROVIDER
    try:
        if provider == "console":
            logger.info("[SMS:%s] %s -> %s", event_type, _mask_recipient(phone), message)
            return NotificationLog.objects.create(
                channel="SMS",
                recipient=_mask_recipient(phone),
                event_type=event_type,
                message_preview=message[:280],
                status="SIMULATED",
                provider_response="Console SMS provider (dev mode)",
            )

        if provider == "twilio":
            if not (settings.SMS_TWILIO_ACCOUNT_SID and settings.SMS_TWILIO_AUTH_TOKEN and settings.SMS_TWILIO_FROM_NUMBER):
                raise RuntimeError("Twilio credentials are not fully configured.")
            url = f"https://api.twilio.com/2010-04-01/Accounts/{settings.SMS_TWILIO_ACCOUNT_SID}/Messages.json"
            resp = requests.post(
                url,
                data={"From": settings.SMS_TWILIO_FROM_NUMBER, "To": phone, "Body": message},
                auth=(settings.SMS_TWILIO_ACCOUNT_SID, settings.SMS_TWILIO_AUTH_TOKEN),
                timeout=10,
            )
            resp.raise_for_status()
            return NotificationLog.objects.create(
                channel="SMS",
                recipient=_mask_recipient(phone),
                event_type=event_type,
                message_preview=message[:280],
                status="SENT",
                provider_response=f"Twilio HTTP {resp.status_code}",
            )

        if provider == "brevo":
            brevo_key = (settings.SMS_API_KEY or getattr(settings, "EMAIL_API_KEY", "")).strip()
            if not brevo_key:
                raise RuntimeError("Brevo API key missing (set SMS_API_KEY or EMAIL_API_KEY).")
            digits_phone = re.sub(r"\D", "", phone)
            if len(digits_phone) < 8:
                raise RuntimeError("Recipient phone number must include country code (e.g. +919876543210).")
            sender_id = re.sub(r"[^A-Za-z0-9]", "", settings.SMS_SENDER_ID or "AARIFW")[:11] or "AARIFW"
            sms_type = (
                "marketing"
                if event_type in {"promotional_offer", "festival_offer", "new_collection_announcement"}
                else "transactional"
            )
            resp = requests.post(
                "https://api.brevo.com/v3/transactionalSMS/send",
                headers={
                    "api-key": brevo_key,
                    "Content-Type": "application/json",
                    "accept": "application/json",
                },
                json={
                    "sender": sender_id,
                    "recipient": digits_phone,
                    "content": message,
                    "type": sms_type,
                    "tag": event_type[:40],
                    "unicodeEnabled": True,
                },
                timeout=10,
            )
            resp.raise_for_status()
            return NotificationLog.objects.create(
                channel="SMS",
                recipient=_mask_recipient(phone),
                event_type=event_type,
                message_preview=message[:280],
                status="SENT",
                provider_response=f"Brevo SMS HTTP {resp.status_code}",
            )

        if provider in {"msg91", "webhook"}:
            if not (settings.SMS_API_URL and settings.SMS_API_KEY):
                raise RuntimeError(f"{provider.upper()} SMS API URL or API key is missing.")
            resp = requests.post(
                settings.SMS_API_URL,
                json={"sender": settings.SMS_SENDER_ID, "to": phone, "message": message},
                headers={"Authorization": f"Bearer {settings.SMS_API_KEY}", "authkey": settings.SMS_API_KEY},
                timeout=10,
            )
            resp.raise_for_status()
            return NotificationLog.objects.create(
                channel="SMS",
                recipient=_mask_recipient(phone),
                event_type=event_type,
                message_preview=message[:280],
                status="SENT",
                provider_response=f"{provider} HTTP {resp.status_code}",
            )

        raise RuntimeError(f"Unsupported SMS_PROVIDER: {provider}")
    except Exception as exc:
        logger.exception("SMS send failure (%s)", event_type)
        AppErrorLog.objects.create(
            level="ERROR",
            source="notifications.send_sms_notification",
            message=f"Failed {event_type} SMS via {provider}: {exc}",
        )
        return NotificationLog.objects.create(
            channel="SMS",
            recipient=_mask_recipient(phone),
            event_type=event_type,
            message_preview=message[:280],
            status="FAILED",
            error_message=str(exc)[:400],
        )


def notify_owner(
    event_type: str,
    subject: str,
    body_text: str,
    sms_text: str,
    html_body: str = "",
) -> None:
    """Send operational alerts to the shop owner AND all active staff members."""
    emails, phones = _get_owner_and_staff_recipients()
    for email in emails:
        send_email_notification(email, event_type, subject, body_text, html_body=html_body)
    for phone in phones:
        send_sms_notification(phone, event_type, sms_text)


def send_registration_notifications(user) -> None:
    profile = getattr(user, "profile", None)
    name = user.first_name or user.username
    send_email_notification(
        user.email,
        "registration_confirmation",
        "Welcome to Aari Fashion World — Your Account & 15% Welcome Gift",
        f"Namaste {name},\n\nWelcome to Aari Fashion World! Your account is ready.\n"
        f"Use coupon WELCOME15 at checkout for 15% off your first saree or Aari blouse.\n"
        f"Your personal referral code: {profile.referral_code if profile else 'N/A'}\n\nWarm regards,\nAari Fashion World",
    )
    if profile and profile.phone:
        send_sms_notification(
            profile.phone,
            "registration_confirmation",
            f"Welcome to Aari Fashion World, {name}! Enjoy 15% off with code WELCOME15.",
        )


def send_order_and_payment_notifications(order, base_url: str = "") -> None:
    method_label = order.payment_channel_detail or order.payment_method
    payment_ref = order.razorpay_payment_id or "Pay on Delivery (COD)"
    item_lines = "\n".join(
        f"- {oi.product_name} ({oi.size} {oi.color_name}) x{oi.quantity}: ₹{oi.line_total_inr}"
        for oi in order.items.all()
    )

    customer_html = _build_order_email_html(order, base_url=base_url, is_owner=False)
    send_email_notification(
        order.user.email,
        "order_payment_confirmation",
        f"Order Confirmed: {order.order_number} — Aari Fashion World",
        f"Dear {order.shipping_full_name},\n\nThank you for shopping with Aari Fashion World.\n"
        f"Order Number: {order.order_number}\nPayment Method: {method_label}\n"
        f"Payment Status: {order.payment_status} ({payment_ref})\n"
        f"Items:\n{item_lines}\n\n"
        f"Order Total: ₹{order.total_inr}\nStatus: {order.status}\n\n"
        f"Track anytime from your Order History.",
        html_body=customer_html,
    )

    customer_phone = order.shipping_phone or (getattr(order.user, "profile", None) and order.user.profile.phone) or ""
    if customer_phone:
        send_sms_notification(
            customer_phone,
            "order_payment_confirmation",
            f"Aari Fashion World: Order {order.order_number} ({method_label}, ₹{order.total_inr}) is Confirmed!",
        )

    owner_html = _build_order_email_html(order, base_url=base_url, is_owner=True)
    notify_owner(
        "owner_new_order_alert",
        f"[Shop Alert] New Order {order.order_number} — ₹{order.total_inr} ({order.payment_method})",
        f"New customer order received!\n\n"
        f"Order #: {order.order_number}\nCustomer: {order.shipping_full_name} ({order.user.email})\n"
        f"Phone: {order.shipping_phone}\n"
        f"Address: {order.shipping_address}, {order.shipping_city} ({order.shipping_country})\n"
        f"Items:\n{item_lines}\n\n"
        f"Method: {method_label} | Payment Status: {order.payment_status}\n"
        f"Total: ₹{order.total_inr}",
        f"New Order {order.order_number}: ₹{order.total_inr} ({order.payment_method}) from {order.shipping_full_name}.",
        html_body=owner_html,
    )


def send_shipping_notifications(order) -> None:
    track_info = f" via {order.courier_name} (Tracking: {order.tracking_number})" if order.tracking_number else ""
    send_email_notification(
        order.user.email,
        "shipping_notification",
        f"Your Order {order.order_number} is {order.status}!",
        f"Dear {order.shipping_full_name},\n\nGood news! Your order {order.order_number} is now {order.status}{track_info}.\n\n"
        f"Aari Fashion World",
    )
    if order.shipping_phone:
        send_sms_notification(
            order.shipping_phone,
            "shipping_notification",
            f"Aari Fashion World: Order {order.order_number} is {order.status}{track_info}.",
        )


def send_return_cancel_notifications(order, req) -> None:
    notify_owner(
        "owner_return_cancel_alert",
        f"[Shop Alert] {req.request_type} Request for {order.order_number}",
        f"A customer submitted a {req.request_type} request.\n\n"
        f"Order #: {order.order_number}\nCustomer: {order.user.email}\n"
        f"Status: {order.status}\nReason: {req.reason}",
        f"Order {order.order_number} {req.request_type} request: {order.status}.",
    )


def send_booking_notifications(booking, base_url: str = "") -> None:
    profile = getattr(booking.user, "profile", None)
    customer_html = _build_booking_email_html(booking, base_url=base_url, is_owner=False)
    send_email_notification(
        booking.user.email,
        "booking_confirmation",
        f"Custom Aari Blouse Booking Received: {booking.booking_code}",
        f"Dear {booking.user.first_name or booking.user.username},\n\n"
        f"We received your custom blouse request ({booking.booking_code}).\n"
        f"Fabric: {booking.fabric} | Sleeve: {booking.sleeve_pattern}\n"
        f"Current Status: {booking.status}\n\n"
        f"Our master Aari artisans will review and update you shortly.",
        html_body=customer_html,
    )
    if profile and profile.phone:
        send_sms_notification(
            profile.phone,
            "booking_confirmation",
            f"Aari Fashion World: Custom Blouse Booking {booking.booking_code} received ({booking.status}).",
        )

    owner_html = _build_booking_email_html(booking, base_url=base_url, is_owner=True)
    notify_owner(
        "owner_new_booking_alert",
        f"[Shop Alert] New Custom Blouse Booking {booking.booking_code}",
        f"New custom Aari blouse request submitted!\n\n"
        f"Booking Code: {booking.booking_code}\nCustomer: {booking.user.email}\n"
        f"Mode: {booking.get_request_mode_display()}\n"
        f"Fabric: {booking.fabric} | Sleeve: {booking.sleeve_pattern}\n"
        f"Bust: {booking.bust_in}\" | Waist: {booking.waist_in}\" | Length: {booking.blouse_length_in}\"\n"
        f"Status: {booking.status}",
        f"New Custom Booking {booking.booking_code} ({booking.fabric}, {booking.status}).",
        html_body=owner_html,
    )


def send_booking_quote_confirmed_notifications(booking) -> None:
    notify_owner(
        "owner_booking_confirmed_alert",
        f"[Shop Alert] Quotation Approved: {booking.booking_code}",
        f"Customer {booking.user.email} approved the quotation for booking {booking.booking_code}.\n"
        f"Quoted Price: ₹{booking.quoted_price_inr or 'TBD'}\nStatus: {booking.status}",
        f"Booking {booking.booking_code} quote approved by customer!",
    )


def send_promotional_announcement(subject: str, message: str, event_type: str = "promotional_offer") -> dict:
    """Send new collection / promo blasts strictly to users & subscribers who gave consent."""
    email_sent = 0
    sms_sent = 0
    seen_emails = set()

    for profile in CustomerProfile.objects.select_related("user").all():
        if profile.marketing_email_consent and profile.user.email:
            email = profile.user.email.lower()
            if email not in seen_emails:
                seen_emails.add(email)
                log = send_email_notification(email, event_type, subject, message)
                if log.status in {"SENT", "SIMULATED"}:
                    email_sent += 1
        if profile.marketing_sms_consent and profile.phone:
            log = send_sms_notification(profile.phone, event_type, f"{subject}: {message[:120]}")
            if log.status in {"SENT", "SIMULATED"}:
                sms_sent += 1

    for sub in NewsletterSubscriber.objects.filter(consented=True):
        email = sub.email.lower()
        if email not in seen_emails:
            seen_emails.add(email)
            log = send_email_notification(email, event_type, subject, message)
            if log.status in {"SENT", "SIMULATED"}:
                email_sent += 1

    return {"emails_processed": email_sent, "sms_processed": sms_sent}
