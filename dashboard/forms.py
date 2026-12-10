from django import forms
from catalog.models import Product, ProductVariant
from orders.models import Coupon


class StaffProductForm(forms.ModelForm):
    class Meta:
        model = Product
        fields = [
            "category",
            "name",
            "sku",
            "short_description",
            "description",
            "fabric",
            "care_instructions",
            "price_inr",
            "discount_percent",
            "stock",
            "collection_tier",
            "is_new_arrival",
            "is_best_seller",
            "is_budget",
            "is_premium",
            "is_festival",
            "is_special_offer",
            "is_combo",
            "is_active",
        ]
        widgets = {
            "description": forms.Textarea(attrs={"rows": 3}),
        }


class StaffVariantForm(forms.ModelForm):
    class Meta:
        model = ProductVariant
        fields = ["size", "color_name", "color_hex", "stock", "price_adjustment_inr"]


class StaffCouponForm(forms.ModelForm):
    class Meta:
        model = Coupon
        fields = [
            "code",
            "title",
            "discount_type",
            "value",
            "min_order_inr",
            "max_discount_inr",
            "is_welcome_coupon",
            "is_festival",
            "is_active",
            "usage_limit",
        ]
