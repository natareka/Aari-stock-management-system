import secrets
from django.contrib.auth.models import User
from django.db import models
from django.db.models.signals import post_save
from django.dispatch import receiver


def generate_referral_code() -> str:
    return "AARI" + secrets.token_hex(3).upper()


class CustomerProfile(models.Model):
    MARKET_CHOICES = [
        ("IN", "India"),
        ("SG", "Singapore"),
    ]
    CURRENCY_CHOICES = [
        ("INR", "Indian Rupee (₹)"),
        ("SGD", "Singapore Dollar (S$)"),
    ]

    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name="profile")
    phone = models.CharField(max_length=20, blank=True)
    preferred_market = models.CharField(max_length=2, choices=MARKET_CHOICES, default="IN")
    preferred_currency = models.CharField(max_length=3, choices=CURRENCY_CHOICES, default="INR")
    referral_code = models.CharField(max_length=16, unique=True, default=generate_referral_code)
    referred_by = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="referrals_made",
    )
    referral_credit_inr = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    marketing_email_consent = models.BooleanField(default=True)
    marketing_sms_consent = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self) -> str:
        return f"{self.user.username} ({self.referral_code})"


class Address(models.Model):
    COUNTRY_CHOICES = [
        ("IN", "India"),
        ("SG", "Singapore"),
    ]

    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="addresses")
    full_name = models.CharField(max_length=120)
    phone = models.CharField(max_length=20)
    address_line_1 = models.CharField(max_length=255)
    address_line_2 = models.CharField(max_length=255, blank=True)
    city = models.CharField(max_length=100)
    state = models.CharField(max_length=100, blank=True)
    postal_code = models.CharField(max_length=20)
    country = models.CharField(max_length=2, choices=COUNTRY_CHOICES, default="IN")
    is_default = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-is_default", "-created_at"]
        verbose_name_plural = "Addresses"

    def save(self, *args, **kwargs):
        if self.is_default:
            Address.objects.filter(user=self.user, is_default=True).exclude(pk=self.pk).update(
                is_default=False
            )
        super().save(*args, **kwargs)

    def __str__(self) -> str:
        return f"{self.full_name} - {self.city}, {self.get_country_display()}"


@receiver(post_save, sender=User)
def ensure_customer_profile(sender, instance: User, created: bool, **kwargs):
    if created:
        CustomerProfile.objects.get_or_create(user=instance)
