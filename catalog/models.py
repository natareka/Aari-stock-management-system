from decimal import Decimal
from django.contrib.auth.models import User
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.db.models import Avg
from django.urls import reverse
from django.utils.text import slugify


class Category(models.Model):
    name = models.CharField(max_length=120, unique=True)
    slug = models.SlugField(max_length=140, unique=True, blank=True)
    description = models.TextField(blank=True)
    image = models.ImageField(upload_to="categories/", blank=True, null=True)
    display_order = models.PositiveIntegerField(default=0)
    is_featured = models.BooleanField(default=True)

    class Meta:
        ordering = ["display_order", "name"]
        verbose_name_plural = "Categories"

    def save(self, *args, **kwargs):
        if not self.slug:
            self.slug = slugify(self.name)
        super().save(*args, **kwargs)

    def get_absolute_url(self) -> str:
        return f"{reverse('catalog:product_list')}?category={self.slug}"

    def __str__(self) -> str:
        return self.name


class Product(models.Model):
    TIER_CHOICES = [
        ("budget", "Budget Friendly"),
        ("standard", "Everyday Classic"),
        ("premium", "Premium Designer"),
        ("bridal", "Bridal Couture"),
    ]

    category = models.ForeignKey(Category, on_delete=models.PROTECT, related_name="products")
    name = models.CharField(max_length=180)
    slug = models.SlugField(max_length=200, unique=True, blank=True)
    sku = models.CharField(max_length=40, unique=True)
    short_description = models.CharField(max_length=255)
    description = models.TextField()
    fabric = models.CharField(max_length=120, blank=True)
    care_instructions = models.CharField(max_length=200, default="Dry clean recommended")
    price_inr = models.DecimalField(max_digits=10, decimal_places=2)
    discount_percent = models.PositiveIntegerField(
        default=0, validators=[MinValueValidator(0), MaxValueValidator(90)]
    )
    stock = models.PositiveIntegerField(default=10)
    collection_tier = models.CharField(max_length=20, choices=TIER_CHOICES, default="standard")

    # Carousel & merchandising flags
    is_new_arrival = models.BooleanField(default=False)
    is_best_seller = models.BooleanField(default=False)
    is_budget = models.BooleanField(default=False)
    is_premium = models.BooleanField(default=False)
    is_festival = models.BooleanField(default=False)
    is_special_offer = models.BooleanField(default=False)
    is_combo = models.BooleanField(default=False)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]

    def save(self, *args, **kwargs):
        if not self.slug:
            base = slugify(self.name)
            candidate = base
            counter = 1
            while Product.objects.filter(slug=candidate).exclude(pk=self.pk).exists():
                counter += 1
                candidate = f"{base}-{counter}"
            self.slug = candidate
        super().save(*args, **kwargs)

    @property
    def discounted_price_inr(self) -> Decimal:
        if self.discount_percent <= 0:
            return self.price_inr
        factor = (Decimal("100") - Decimal(self.discount_percent)) / Decimal("100")
        return (self.price_inr * factor).quantize(Decimal("0.01"))

    @property
    def savings_inr(self) -> Decimal:
        return (self.price_inr - self.discounted_price_inr).quantize(Decimal("0.01"))

    @property
    def average_rating(self) -> float:
        agg = self.reviews.aggregate(avg=Avg("rating"))["avg"]
        return round(float(agg), 1) if agg else 4.8

    @property
    def review_count(self) -> int:
        return self.reviews.count()

    @property
    def primary_image(self):
        img = self.images.filter(is_primary=True).first() or self.images.first()
        return img

    @property
    def available_sizes(self):
        return list(
            self.variants.values_list("size", flat=True).distinct()
        )

    @property
    def available_colors(self):
        seen = {}
        for v in self.variants.all():
            if v.color_name not in seen:
                seen[v.color_name] = v.color_hex
        return [{"name": k, "hex": val} for k, val in seen.items()]

    def get_absolute_url(self) -> str:
        return reverse("catalog:product_detail", kwargs={"slug": self.slug})

    def __str__(self) -> str:
        return self.name


class ProductImage(models.Model):
    product = models.ForeignKey(Product, on_delete=models.CASCADE, related_name="images")
    image = models.ImageField(upload_to="products/")
    alt_text = models.CharField(max_length=160, blank=True)
    color_name = models.CharField(max_length=60, blank=True)
    is_primary = models.BooleanField(default=False)
    display_order = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ["-is_primary", "display_order", "id"]

    def save(self, *args, **kwargs):
        if self.is_primary:
            ProductImage.objects.filter(product=self.product, is_primary=True).exclude(
                pk=self.pk
            ).update(is_primary=False)
        super().save(*args, **kwargs)

    def __str__(self) -> str:
        return f"{self.product.name} image #{self.pk}"


class ProductVariant(models.Model):
    product = models.ForeignKey(Product, on_delete=models.CASCADE, related_name="variants")
    size = models.CharField(max_length=20, default="Free Size")
    color_name = models.CharField(max_length=50, default="Royal Maroon")
    color_hex = models.CharField(max_length=7, default="#6B0F2B")
    stock = models.PositiveIntegerField(default=10)
    price_adjustment_inr = models.DecimalField(max_digits=8, decimal_places=2, default=0)

    class Meta:
        unique_together = ("product", "size", "color_name")
        ordering = ["size", "color_name"]

    def __str__(self) -> str:
        return f"{self.product.name} ({self.size}, {self.color_name})"


class ProductReview(models.Model):
    product = models.ForeignKey(Product, on_delete=models.CASCADE, related_name="reviews")
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="product_reviews")
    rating = models.PositiveIntegerField(validators=[MinValueValidator(1), MaxValueValidator(5)])
    title = models.CharField(max_length=120)
    comment = models.TextField()
    is_verified_purchase = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self) -> str:
        return f"{self.product.name} - {self.rating}/5 by {self.user.username}"


class WishlistItem(models.Model):
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="wishlist_items")
    product = models.ForeignKey(Product, on_delete=models.CASCADE, related_name="wishlisted_by")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = ("user", "product")
        ordering = ["-created_at"]

    def __str__(self) -> str:
        return f"{self.user.username} -> {self.product.name}"


class BannerSlide(models.Model):
    title = models.CharField(max_length=140)
    subtitle = models.CharField(max_length=240)
    badge_text = models.CharField(max_length=60, default="Festival Edit")
    cta_label = models.CharField(max_length=50, default="Shop Collection")
    cta_url = models.CharField(max_length=200, default="/shop/")
    image = models.ImageField(upload_to="banners/", blank=True, null=True)
    display_order = models.PositiveIntegerField(default=0)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["display_order", "id"]

    def __str__(self) -> str:
        return self.title


class NewsletterSubscriber(models.Model):
    email = models.EmailField(unique=True)
    consented = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self) -> str:
        return self.email
