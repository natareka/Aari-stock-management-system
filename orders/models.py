from decimal import Decimal
import secrets
from django.contrib.auth.models import User
from django.db import models
from django.utils import timezone

from catalog.models import Product, ProductVariant


def generate_order_number() -> str:
    return f"AFW-{timezone.now().strftime('%y%m%d')}-{secrets.token_hex(2).upper()}"


class Cart(models.Model):
    user = models.OneToOneField(User, on_delete=models.CASCADE, null=True, blank=True, related_name="cart")
    session_key = models.CharField(max_length=64, blank=True, db_index=True)
    coupon_code = models.CharField(max_length=40, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self) -> str:
        return f"Cart #{self.pk} ({self.user or self.session_key})"


class CartItem(models.Model):
    cart = models.ForeignKey(Cart, on_delete=models.CASCADE, related_name="items")
    product = models.ForeignKey(Product, on_delete=models.CASCADE)
    variant = models.ForeignKey(ProductVariant, on_delete=models.SET_NULL, null=True, blank=True)
    quantity = models.PositiveIntegerField(default=1)
    added_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = ("cart", "product", "variant")

    @property
    def unit_price_inr(self) -> Decimal:
        base = self.product.discounted_price_inr
        adj = self.variant.price_adjustment_inr if self.variant else Decimal("0.00")
        return (base + adj).quantize(Decimal("0.01"))

    @property
    def line_total_inr(self) -> Decimal:
        return (self.unit_price_inr * self.quantity).quantize(Decimal("0.01"))


class Coupon(models.Model):
    DISCOUNT_TYPES = [
        ("percent", "Percentage (%)"),
        ("fixed", "Fixed Amount (₹)"),
    ]

    code = models.CharField(max_length=40, unique=True)
    title = models.CharField(max_length=120)
    discount_type = models.CharField(max_length=10, choices=DISCOUNT_TYPES, default="percent")
    value = models.DecimalField(max_digits=8, decimal_places=2)
    min_order_inr = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    max_discount_inr = models.DecimalField(max_digits=10, decimal_places=2, default=1500)
    is_welcome_coupon = models.BooleanField(default=False)
    is_festival = models.BooleanField(default=False)
    is_active = models.BooleanField(default=True)
    valid_from = models.DateTimeField(default=timezone.now)
    valid_to = models.DateTimeField(null=True, blank=True)
    usage_limit = models.PositiveIntegerField(default=500)
    times_used = models.PositiveIntegerField(default=0)

    def is_currently_valid(self) -> bool:
        now = timezone.now()
        if not self.is_active:
            return False
        if self.valid_from and now < self.valid_from:
            return False
        if self.valid_to and now > self.valid_to:
            return False
        if self.times_used >= self.usage_limit:
            return False
        return True

    def compute_discount_inr(self, subtotal_inr: Decimal) -> Decimal:
        if subtotal_inr < self.min_order_inr or not self.is_currently_valid():
            return Decimal("0.00")
        if self.discount_type == "percent":
            disc = (subtotal_inr * self.value / Decimal("100")).quantize(Decimal("0.01"))
        else:
            disc = self.value
        if self.max_discount_inr > 0:
            disc = min(disc, self.max_discount_inr)
        return min(disc, subtotal_inr)

    def __str__(self) -> str:
        return f"{self.code} ({self.title})"


class ShippingRule(models.Model):
    COUNTRY_CHOICES = [
        ("IN", "India"),
        ("SG", "Singapore"),
    ]
    country = models.CharField(max_length=2, choices=COUNTRY_CHOICES, unique=True)
    flat_fee_inr = models.DecimalField(max_digits=8, decimal_places=2)
    free_above_inr = models.DecimalField(max_digits=10, decimal_places=2)
    estimated_days = models.CharField(max_length=60, default="3–6 business days")
    is_active = models.BooleanField(default=True)

    def __str__(self) -> str:
        return f"{self.get_country_display()} Shipping Rule"


class Order(models.Model):
    STATUS_CHOICES = [
        ("Pending", "Pending"),
        ("Confirmed", "Confirmed"),
        ("Packed", "Packed"),
        ("Shipped", "Shipped"),
        ("Delivered", "Delivered"),
        ("Cancelled", "Cancelled"),
        ("Return Requested", "Return Requested"),
        ("Returned", "Returned"),
    ]
    PAYMENT_STATUS_CHOICES = [
        ("Pending", "Pending"),
        ("Paid", "Paid"),
        ("COD Pending", "Cash on Delivery (Pay on Delivery)"),
        ("Failed", "Failed"),
        ("Refunded", "Refunded"),
    ]
    PAYMENT_METHOD_CHOICES = [
        ("UPI", "UPI (GPay / PhonePe / Paytm / BHIM)"),
        ("NETBANKING", "Net Banking (All Major Banks)"),
        ("CARD", "Credit / Debit Card & Wallets"),
        ("COD", "Cash on Delivery (India Only)"),
    ]

    order_number = models.CharField(max_length=30, unique=True, default=generate_order_number)
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="orders")
    status = models.CharField(max_length=24, choices=STATUS_CHOICES, default="Pending")
    payment_status = models.CharField(max_length=20, choices=PAYMENT_STATUS_CHOICES, default="Pending")
    payment_method = models.CharField(max_length=20, choices=PAYMENT_METHOD_CHOICES, default="UPI")
    payment_channel_detail = models.CharField(max_length=100, blank=True)

    # Razorpay details (never store secret keys)
    razorpay_order_id = models.CharField(max_length=80, blank=True, db_index=True)
    razorpay_payment_id = models.CharField(max_length=80, blank=True)
    razorpay_signature = models.CharField(max_length=255, blank=True)
    is_test_payment = models.BooleanField(default=True)

    # Shipping snapshot
    shipping_full_name = models.CharField(max_length=120)
    shipping_phone = models.CharField(max_length=20)
    shipping_address = models.TextField()
    shipping_city = models.CharField(max_length=100)
    shipping_state = models.CharField(max_length=100, blank=True)
    shipping_postal_code = models.CharField(max_length=20)
    shipping_country = models.CharField(max_length=2, default="IN")

    # Financials (canonical INR + displayed currency)
    currency = models.CharField(max_length=3, default="INR")
    subtotal_inr = models.DecimalField(max_digits=10, decimal_places=2)
    discount_inr = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    referral_credit_used_inr = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    shipping_fee_inr = models.DecimalField(max_digits=8, decimal_places=2, default=0)
    cod_fee_inr = models.DecimalField(max_digits=8, decimal_places=2, default=0)
    total_inr = models.DecimalField(max_digits=10, decimal_places=2)
    coupon_code = models.CharField(max_length=40, blank=True)

    tracking_number = models.CharField(max_length=80, blank=True)
    courier_name = models.CharField(max_length=80, blank=True)
    notes = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self) -> str:
        return f"{self.order_number} ({self.status})"


class OrderItem(models.Model):
    order = models.ForeignKey(Order, on_delete=models.CASCADE, related_name="items")
    product = models.ForeignKey(Product, on_delete=models.SET_NULL, null=True)
    product_name = models.CharField(max_length=180)
    size = models.CharField(max_length=20, blank=True)
    color_name = models.CharField(max_length=50, blank=True)
    quantity = models.PositiveIntegerField(default=1)
    unit_price_inr = models.DecimalField(max_digits=10, decimal_places=2)
    line_total_inr = models.DecimalField(max_digits=10, decimal_places=2)

    def __str__(self) -> str:
        return f"{self.product_name} x{self.quantity}"


class OrderStatusHistory(models.Model):
    order = models.ForeignKey(Order, on_delete=models.CASCADE, related_name="status_history")
    status = models.CharField(max_length=30)
    note = models.CharField(max_length=255, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["created_at"]


class PaymentAttemptLog(models.Model):
    order = models.ForeignKey(Order, on_delete=models.CASCADE, related_name="payment_logs")
    gateway = models.CharField(max_length=30, default="Razorpay")
    payment_method = models.CharField(max_length=20, default="UPI")
    payment_channel = models.CharField(max_length=100, blank=True)
    razorpay_order_id = models.CharField(max_length=80, blank=True)
    razorpay_payment_id = models.CharField(max_length=80, blank=True)
    status = models.CharField(max_length=30)  # CREATED, VERIFIED, COD_CONFIRMED, FAILED, WEBHOOK_VERIFIED
    amount_inr = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    error_reason = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]


class ReturnCancellationRequest(models.Model):
    REQUEST_TYPES = [
        ("Cancel", "Order Cancellation"),
        ("Return", "Return / Exchange"),
    ]
    STATUS_CHOICES = [
        ("Pending", "Pending Review"),
        ("Approved", "Approved"),
        ("Rejected", "Rejected"),
        ("Completed", "Completed"),
    ]

    order = models.ForeignKey(Order, on_delete=models.CASCADE, related_name="return_requests")
    user = models.ForeignKey(User, on_delete=models.CASCADE)
    request_type = models.CharField(max_length=12, choices=REQUEST_TYPES)
    reason = models.TextField()
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default="Pending")
    admin_notes = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
