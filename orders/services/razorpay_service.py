import hashlib
import hmac
import logging
import re
import secrets
from decimal import Decimal
from django.conf import settings

logger = logging.getLogger(__name__)

UPI_VPA_REGEX = re.compile(r"^[a-zA-Z0-9.\-_]{2,256}@[a-zA-Z]{2,64}$")
IN_PIN_REGEX = re.compile(r"^[1-9][0-9]{5}$")
SG_POSTAL_REGEX = re.compile(r"^[0-9]{6}$")
IN_MOBILE_REGEX = re.compile(r"^(?:\+?91[\-\s]?)?[6-9][0-9]{9}$")
SG_MOBILE_REGEX = re.compile(r"^(?:\+?65[\-\s]?)?[896][0-9]{7}$")

COD_MIN_INR = Decimal("299.00")
COD_MAX_INR = Decimal("15000.00")
COD_FEE_INR = Decimal("49.00")
COD_FREE_ABOVE_INR = Decimal("2499.00")

NETBANKING_BANKS = {
    "HDFC": "HDFC Bank",
    "ICIC": "ICICI Bank",
    "SBIN": "State Bank of India (SBI)",
    "UTIB": "Axis Bank",
    "KKBK": "Kotak Mahindra Bank",
    "YESB": "Yes Bank",
    "IDFB": "IDFC FIRST Bank",
    "PUNB": "Punjab National Bank",
}


def is_razorpay_configured() -> bool:
    return bool(settings.RAZORPAY_KEY_ID and settings.RAZORPAY_KEY_SECRET)


def is_test_key_mode() -> bool:
    if not is_razorpay_configured():
        return True
    return settings.RAZORPAY_KEY_ID.startswith("rzp_test_")


def validate_upi_vpa(vpa: str) -> tuple[bool, str]:
    cleaned = (vpa or "").strip().lower()
    if not cleaned:
        return False, "Please enter a valid UPI ID (e.g. name@okicici or 9876543210@ybl)."
    if not UPI_VPA_REGEX.match(cleaned):
        return False, "Invalid UPI ID format. Use name@bankhandle (e.g. priya@oksbi)."
    return True, cleaned


def mask_upi_vpa(vpa: str) -> str:
    cleaned = (vpa or "").strip()
    if "@" not in cleaned:
        return cleaned
    user_part, handle = cleaned.split("@", 1)
    if len(user_part) <= 2:
        masked = user_part[0] + "*"
    else:
        masked = user_part[:2] + "***" + user_part[-1]
    return f"{masked}@{handle}"


def validate_netbanking_bank(bank_code: str) -> tuple[bool, str]:
    code = (bank_code or "").strip().upper()
    if code not in NETBANKING_BANKS:
        return False, "Please select a supported Net Banking bank."
    return True, NETBANKING_BANKS[code]


def validate_cod_eligibility(country: str, net_subtotal_inr: Decimal, phone: str = "") -> tuple[bool, str]:
    if country != "IN":
        return False, "Cash on Delivery (COD) is available only for India delivery addresses."
    if net_subtotal_inr < COD_MIN_INR:
        return False, f"Cash on Delivery requires a minimum order of ₹{int(COD_MIN_INR)}."
    if net_subtotal_inr > COD_MAX_INR:
        return False, f"Cash on Delivery is capped at ₹{int(COD_MAX_INR):,}. Please pay via UPI, Net Banking, or Card."
    if phone and not IN_MOBILE_REGEX.match(phone.strip()):
        return False, "A valid 10-digit Indian mobile number is required for Cash on Delivery."
    return True, ""


def compute_cod_fee_inr(payment_method: str, net_subtotal_inr: Decimal) -> Decimal:
    if payment_method != "COD":
        return Decimal("0.00")
    if net_subtotal_inr >= COD_FREE_ABOVE_INR:
        return Decimal("0.00")
    return COD_FEE_INR


def to_gateway_amount_subunits(amount_inr: Decimal, currency: str) -> tuple[int, str]:
    """Convert canonical INR amount to Razorpay smallest currency subunit (paise / cents)."""
    if currency == "SGD":
        sgd = (amount_inr * Decimal(str(settings.SGD_EXCHANGE_RATE))).quantize(Decimal("0.01"))
        return max(100, int(sgd * 100)), "SGD"
    return max(100, int(amount_inr * 100)), "INR"


def create_razorpay_order(order) -> dict:
    """
    Create a Razorpay Order server-side for prepaid methods (UPI / Net Banking / Card).
    If RAZORPAY_KEY_ID / SECRET are configured, calls Razorpay Orders API.
    If not configured, creates a clearly labeled local TEST-SIMULATOR order so local testing works
    without claiming live payment capability.
    """
    amount_subunits, gateway_currency = to_gateway_amount_subunits(order.total_inr, order.currency)

    if is_razorpay_configured():
        import razorpay

        client = razorpay.Client(auth=(settings.RAZORPAY_KEY_ID, settings.RAZORPAY_KEY_SECRET))
        payload = {
            "amount": amount_subunits,
            "currency": gateway_currency,
            "receipt": order.order_number,
            "notes": {
                "order_number": order.order_number,
                "customer_email": order.user.email,
                "market": order.shipping_country,
                "payment_method": order.payment_method,
                "channel_detail": order.payment_channel_detail,
            },
        }
        rzp_order = client.order.create(data=payload)
        return {
            "mode": "razorpay_test" if is_test_key_mode() else "razorpay_live",
            "razorpay_order_id": rzp_order["id"],
            "amount": rzp_order["amount"],
            "currency": rzp_order["currency"],
            "key_id": settings.RAZORPAY_KEY_ID,
        }

    # Unconfigured local test-mode fallback (no live gateway claim)
    sim_order_id = f"order_sim_{secrets.token_hex(6)}"
    return {
        "mode": "local_simulator",
        "razorpay_order_id": sim_order_id,
        "amount": amount_subunits,
        "currency": gateway_currency,
        "key_id": "",
    }


def compute_local_sim_signature(razorpay_order_id: str, razorpay_payment_id: str) -> str:
    msg = f"{razorpay_order_id}|{razorpay_payment_id}".encode("utf-8")
    return hmac.new(b"local_test_simulator_only", msg, hashlib.sha256).hexdigest()


def verify_payment_signature(
    razorpay_order_id: str,
    razorpay_payment_id: str,
    razorpay_signature: str,
) -> bool:
    """Verify Razorpay payment signature using HMAC-SHA256 server-side."""
    if not razorpay_order_id or not razorpay_payment_id or not razorpay_signature:
        return False

    if is_razorpay_configured() and not razorpay_order_id.startswith("order_sim_"):
        msg = f"{razorpay_order_id}|{razorpay_payment_id}".encode("utf-8")
        expected = hmac.new(
            settings.RAZORPAY_KEY_SECRET.encode("utf-8"), msg, hashlib.sha256
        ).hexdigest()
        return hmac.compare_digest(expected, razorpay_signature)

    if not is_razorpay_configured() and razorpay_order_id.startswith("order_sim_"):
        expected = compute_local_sim_signature(razorpay_order_id, razorpay_payment_id)
        return hmac.compare_digest(expected, razorpay_signature)

    return False


def verify_webhook_signature(payload_bytes: bytes, signature_header: str) -> bool:
    """Verify Razorpay webhook payload signature using RAZORPAY_WEBHOOK_SECRET."""
    secret = settings.RAZORPAY_WEBHOOK_SECRET
    if not secret or not signature_header:
        return False
    expected = hmac.new(secret.encode("utf-8"), payload_bytes, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, signature_header)
