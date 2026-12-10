import secrets
from django.contrib.auth.models import User
from django.db import models
from django.utils import timezone


def generate_booking_code() -> str:
    return f"AARI-{timezone.now().strftime('%y%m')}-{secrets.token_hex(2).upper()}"


class BlouseDesignTemplate(models.Model):
    name = models.CharField(max_length=140)
    slug = models.SlugField(unique=True)
    style_category = models.CharField(max_length=80, default="Bridal Aari")
    base_price_inr = models.DecimalField(max_digits=10, decimal_places=2)
    estimated_days = models.PositiveIntegerField(default=10)
    description = models.TextField()
    preview_image = models.ImageField(upload_to="blouse_designs/", blank=True, null=True)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["base_price_inr", "name"]

    def __str__(self) -> str:
        return f"{self.name} (from ₹{int(self.base_price_inr)})"


class CustomBlouseBooking(models.Model):
    FABRIC_CHOICES = [
        ("Raw Silk", "Pure Raw Silk"),
        ("Kanjeevaram Silk", "Kanjeevaram Silk"),
        ("Velvet", "Royal Velvet"),
        ("Organza", "Silk Organza"),
        ("Cotton Silk", "Handloom Cotton Silk"),
        ("Customer Fabric", "I Will Send My Saree Blouse Piece"),
    ]
    SLEEVE_CHOICES = [
        ("Elbow Sleeve", "Elbow Length Sleeve"),
        ("Short Cap", "Short Cap Sleeve"),
        ("Full Bridal", "Full Sleeve Bridal"),
        ("Puff Sleeve", "Traditional Puff Sleeve"),
        ("Cold Shoulder", "Designer Cold Shoulder"),
        ("Sleeveless", "Sleeveless"),
    ]
    STATUS_CHOICES = [
        ("Quotation Requested", "Quotation Requested"),
        ("Quoted", "Quotation Sent"),
        ("Confirmed", "Booking Confirmed"),
        ("Embroidery In Progress", "Aari Embroidery In Progress"),
        ("Stitching", "Tailoring & Stitching"),
        ("Ready", "Quality Checked & Ready"),
        ("Shipped", "Shipped"),
        ("Completed", "Completed"),
        ("Cancelled", "Cancelled"),
    ]
    REQUEST_MODES = [
        ("quotation", "Request Price Quotation First"),
        ("book_now", "Book Custom Design Directly"),
    ]

    booking_code = models.CharField(max_length=24, unique=True, default=generate_booking_code)
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="blouse_bookings")
    design_template = models.ForeignKey(
        BlouseDesignTemplate, on_delete=models.SET_NULL, null=True, blank=True
    )
    request_mode = models.CharField(max_length=20, choices=REQUEST_MODES, default="quotation")
    reference_image = models.ImageField(upload_to="booking_references/", blank=True, null=True)

    fabric = models.CharField(max_length=60, choices=FABRIC_CHOICES, default="Raw Silk")
    sleeve_pattern = models.CharField(max_length=60, choices=SLEEVE_CHOICES, default="Elbow Sleeve")
    color_preference = models.CharField(max_length=60, default="Royal Maroon & Antique Gold")

    # Measurements (inches)
    bust_in = models.DecimalField(max_digits=5, decimal_places=1)
    waist_in = models.DecimalField(max_digits=5, decimal_places=1)
    shoulder_in = models.DecimalField(max_digits=5, decimal_places=1)
    blouse_length_in = models.DecimalField(max_digits=5, decimal_places=1)
    sleeve_length_in = models.DecimalField(max_digits=5, decimal_places=1)
    armhole_in = models.DecimalField(max_digits=5, decimal_places=1, default=15.0)
    front_neck_depth_in = models.DecimalField(max_digits=5, decimal_places=1, default=6.5)
    back_neck_depth_in = models.DecimalField(max_digits=5, decimal_places=1, default=9.5)

    occasion_date = models.DateField(null=True, blank=True)
    custom_notes = models.TextField(blank=True)

    quoted_price_inr = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)
    status = models.CharField(max_length=32, choices=STATUS_CHOICES, default="Quotation Requested")
    staff_notes = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self) -> str:
        return f"{self.booking_code} ({self.user.username} - {self.status})"
