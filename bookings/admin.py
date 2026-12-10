from django.contrib import admin
from bookings.models import BlouseDesignTemplate, CustomBlouseBooking


@admin.register(BlouseDesignTemplate)
class BlouseDesignTemplateAdmin(admin.ModelAdmin):
    list_display = ("name", "style_category", "base_price_inr", "estimated_days", "is_active")
    prepopulated_fields = {"slug": ("name",)}


@admin.register(CustomBlouseBooking)
class CustomBlouseBookingAdmin(admin.ModelAdmin):
    list_display = ("booking_code", "user", "fabric", "sleeve_pattern", "quoted_price_inr", "status", "created_at")
    list_filter = ("status", "fabric", "request_mode")
    search_fields = ("booking_code", "user__email", "user__username")
