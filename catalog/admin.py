from django.contrib import admin
from catalog.models import (
    BannerSlide,
    Category,
    NewsletterSubscriber,
    Product,
    ProductImage,
    ProductReview,
    ProductVariant,
    WishlistItem,
)


class ProductImageInline(admin.TabularInline):
    model = ProductImage
    extra = 1


class ProductVariantInline(admin.TabularInline):
    model = ProductVariant
    extra = 1


@admin.register(Category)
class CategoryAdmin(admin.ModelAdmin):
    list_display = ("name", "slug", "display_order", "is_featured")
    prepopulated_fields = {"slug": ("name",)}


@admin.register(Product)
class ProductAdmin(admin.ModelAdmin):
    list_display = ("name", "category", "sku", "price_inr", "discount_percent", "stock", "collection_tier", "is_active")
    list_filter = ("category", "collection_tier", "is_new_arrival", "is_best_seller", "is_festival", "is_active")
    search_fields = ("name", "sku", "short_description")
    prepopulated_fields = {"slug": ("name",)}
    inlines = [ProductImageInline, ProductVariantInline]


@admin.register(BannerSlide)
class BannerSlideAdmin(admin.ModelAdmin):
    list_display = ("title", "badge_text", "display_order", "is_active")


admin.site.register(ProductReview)
admin.site.register(WishlistItem)
admin.site.register(NewsletterSubscriber)
