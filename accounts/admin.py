from django.contrib import admin
from accounts.models import Address, CustomerProfile


@admin.register(CustomerProfile)
class CustomerProfileAdmin(admin.ModelAdmin):
    list_display = ("user", "phone", "preferred_market", "preferred_currency", "referral_code", "referral_credit_inr")
    search_fields = ("user__username", "user__email", "phone", "referral_code")


@admin.register(Address)
class AddressAdmin(admin.ModelAdmin):
    list_display = ("full_name", "user", "city", "country", "postal_code", "is_default")
    list_filter = ("country", "is_default")
    search_fields = ("full_name", "city", "postal_code", "user__email")
