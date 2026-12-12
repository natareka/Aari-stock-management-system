import logging
from email.utils import parseaddr
import requests
from django.conf import settings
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


def _send_via_https_email_api(recipient: str, subject: str, body_text: str) -> str | None:
    provider = getattr(settings, "EMAIL_API_PROVIDER", "").strip().lower()
    api_key = getattr(settings, "EMAIL_API_KEY", "").strip()
    if not provider or not api_key:
        return None

    sender_name, sender_email = parseaddr(settings.DEFAULT_FROM_EMAIL)
    if not sender_email:
        sender_email = settings.EMAIL_HOST_USER or "noreply@aarifashionworld.example"

    if provider == "brevo":
        resp = requests.post(
            "https://api.brevo.com/v3/smtp/email",
            headers={"api-key": api_key, "Content-Type": "application/json"},
            json={
                "sender": {"name": sender_name or "Aari Fashion World", "email": sender_email},
                "to": [{"email": recipient}],
                "subject": subject,
                "textContent": body_text,
            },
            timeout=10,
        )
        resp.raise_for_status()
        return f"Brevo HTTPS API HTTP {resp.status_code}"

    if provider == "resend":
        resp = requests.post(
            "https://api.resend.com/emails",
            headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
            json={
                "from": settings.DEFAULT_FROM_EMAIL,
                "to": [recipient],
                "subject": subject,
                "text": body_text,
            },
            timeout=10,
        )
        resp.raise_for_status()
        return f"Resend HTTPS API HTTP {resp.status_code}"

    raise RuntimeError(f"Unsupported EMAIL_API_PROVIDER: {provider}")


def send_email_notification(recipient: str, event_type: str, subject: str, body_text: str) -> NotificationLog:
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
        api_resp = _send_via_https_email_api(recipient, subject, body_text)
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


def notify_owner(event_type: str, subject: str, body_text: str, sms_text: str) -> None:
    """Send operational alerts to the shop owner's STUDIO_EMAIL / STUDIO_PHONE when configured."""
    if settings.STUDIO_EMAIL:
        send_email_notification(settings.STUDIO_EMAIL, event_type, subject, body_text)
    if settings.STUDIO_PHONE:
        send_sms_notification(settings.STUDIO_PHONE, event_type, sms_text)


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


def send_order_and_payment_notifications(order) -> None:
    method_label = order.payment_channel_detail or order.payment_method
    payment_ref = order.razorpay_payment_id or "Pay on Delivery (COD)"
    send_email_notification(
        order.user.email,
        "order_payment_confirmation",
        f"Order Confirmed: {order.order_number} — Aari Fashion World",
        f"Dear {order.shipping_full_name},\n\nThank you for shopping with Aari Fashion World.\n"
        f"Order Number: {order.order_number}\nPayment Method: {method_label}\n"
        f"Payment Status: {order.payment_status} ({payment_ref})\n"
        f"Order Total: ₹{order.total_inr}\nStatus: {order.status}\n\n"
        f"Track anytime from your Order History.",
    )
    if order.shipping_phone:
        send_sms_notification(
            order.shipping_phone,
            "order_payment_confirmation",
            f"Aari Fashion World: Order {order.order_number} ({method_label}, ₹{order.total_inr}) is Confirmed!",
        )

    notify_owner(
        "owner_new_order_alert",
        f"[Shop Alert] New Order {order.order_number} — ₹{order.total_inr} ({order.payment_method})",
        f"New customer order received!\n\n"
        f"Order #: {order.order_number}\nCustomer: {order.shipping_full_name} ({order.user.email})\n"
        f"Phone: {order.shipping_phone}\n"
        f"Address: {order.shipping_address}, {order.shipping_city} ({order.shipping_country})\n"
        f"Method: {method_label} | Payment Status: {order.payment_status}\n"
        f"Total: ₹{order.total_inr}",
        f"New Order {order.order_number}: ₹{order.total_inr} ({order.payment_method}) from {order.shipping_full_name}.",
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


def send_booking_notifications(booking) -> None:
    profile = getattr(booking.user, "profile", None)
    send_email_notification(
        booking.user.email,
        "booking_confirmation",
        f"Custom Aari Blouse Booking Received: {booking.booking_code}",
        f"Dear {booking.user.first_name or booking.user.username},\n\n"
        f"We received your custom blouse request ({booking.booking_code}).\n"
        f"Fabric: {booking.fabric} | Sleeve: {booking.sleeve_pattern}\n"
        f"Current Status: {booking.status}\n\n"
        f"Our master Aari artisans will review and update you shortly.",
    )
    if profile and profile.phone:
        send_sms_notification(
            profile.phone,
            "booking_confirmation",
            f"Aari Fashion World: Custom Blouse Booking {booking.booking_code} received ({booking.status}).",
        )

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
