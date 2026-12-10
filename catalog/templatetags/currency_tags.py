from decimal import Decimal
from django import template
from django.conf import settings

register = template.Library()


def convert_inr(amount_inr, currency: str = "INR") -> Decimal:
    val = Decimal(str(amount_inr or 0))
    if currency == "SGD":
        rate = Decimal(str(settings.SGD_EXCHANGE_RATE))
        return (val * rate).quantize(Decimal("0.01"))
    return val.quantize(Decimal("0.01"))


@register.simple_tag(takes_context=True)
def money(context, amount_inr) -> str:
    currency = context.get("active_currency", "INR")
    converted = convert_inr(amount_inr, currency)
    if currency == "SGD":
        return f"S${converted:,.2f}"
    # Format INR nicely without unnecessary .00 for whole numbers
    if converted == converted.to_integral_value():
        return f"₹{int(converted):,}"
    return f"₹{converted:,.2f}"


@register.filter
def mul(value, arg):
    try:
        return Decimal(str(value)) * Decimal(str(arg))
    except Exception:
        return 0
