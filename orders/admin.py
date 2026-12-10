from django.contrib import admin
from orders.models import (
    Coupon,
    Order,
    OrderItem,
    PaymentAttemptLog,
    ReturnCancellationRequest,
    ShippingRule,
)


class OrderItemInline(admin.TabularInline):
    model = OrderItem
    extra = 0


@admin.register(Order)
class OrderAdmin(admin.ModelAdmin):
    list_display = ("order_number", "user", "status", "payment_status", "total_inr", "shipping_country", "created_at")
    list_filter = ("status", "payment_status", "shipping_country")
    search_fields = ("order_number", "user__email", "razorpay_order_id", "razorpay_payment_id")
    inlines = [OrderItemInline]


@admin.register(Coupon)
class CouponAdmin(admin.ModelAdmin):
    list_display = ("code", "title", "discount_type", "value", "is_welcome_coupon", "is_festival", "is_active", "times_used")


admin.site.register(ShippingRule)
admin.site.register(PaymentAttemptLog)
admin.site.register(ReturnCancellationRequest)
