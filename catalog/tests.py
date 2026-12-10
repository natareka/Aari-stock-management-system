from decimal import Decimal
from django.contrib.auth.models import User
from django.test import TestCase
from django.urls import reverse

from accounts.models import CustomerProfile
from catalog.models import Category, Product, ProductVariant, WishlistItem


class StorefrontAndAuthTests(TestCase):
    def setUp(self):
        self.cat = Category.objects.create(name="Aari-Work Designer Blouses", display_order=0)
        self.product = Product.objects.create(
            category=self.cat,
            name="Royal Maroon Aari Blouse",
            sku="TST-001",
            short_description="Handcrafted blouse",
            description="Detailed bridal Aari work.",
            price_inr=Decimal("2000.00"),
            discount_percent=10,
            stock=10,
            is_new_arrival=True,
            is_best_seller=True,
            is_premium=True,
            is_festival=True,
        )
        self.variant = ProductVariant.objects.create(
            product=self.product, size="36", color_name="Maroon", stock=10
        )
        self.user = User.objects.create_user(
            username="shopper1", email="shopper1@example.com", password="Password123!"
        )

    def test_homepage_and_product_filters(self):
        resp = self.client.get(reverse("catalog:home"))
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, "Aari Fashion World")
        self.assertContains(resp, "Royal Maroon Aari Blouse")

        resp_search = self.client.get(reverse("catalog:product_list"), {"q": "Maroon"})
        self.assertEqual(resp_search.status_code, 200)
        self.assertContains(resp_search, "Royal Maroon Aari Blouse")

    def test_currency_and_market_preference_switch(self):
        resp = self.client.post(
            reverse("set_preferences"), {"currency": "SGD", "market": "SG", "next": "/"}
        )
        self.assertEqual(resp.status_code, 302)
        self.assertEqual(self.client.session["currency"], "SGD")
        self.assertEqual(self.client.session["market"], "SG")

    def test_email_signin_and_wishlist(self):
        # Sign in using email identifier
        resp = self.client.post(
            reverse("accounts:login"),
            {"identifier": "shopper1@example.com", "password": "Password123!"},
        )
        self.assertEqual(resp.status_code, 302)
        self.assertTrue(int(self.client.session["_auth_user_id"]) == self.user.id)

        # Toggle wishlist
        resp_wish = self.client.post(
            reverse("catalog:wishlist_toggle", args=[self.product.id]),
            HTTP_X_REQUESTED_WITH="XMLHttpRequest",
        )
        self.assertEqual(resp_wish.status_code, 200)
        self.assertTrue(WishlistItem.objects.filter(user=self.user, product=self.product).exists())

    def test_registration_with_referral_code(self):
        referrer_profile = CustomerProfile.objects.get(user=self.user)
        resp = self.client.post(
            reverse("accounts:register"),
            {
                "username": "newbuyer",
                "first_name": "Ananya",
                "last_name": "Rao",
                "email": "ananya@example.com",
                "phone": "+6591234567",
                "preferred_market": "SG",
                "referral_code": referrer_profile.referral_code,
                "marketing_email_consent": "on",
                "password1": "StrongPass99!",
                "password2": "StrongPass99!",
            },
        )
        self.assertEqual(resp.status_code, 302)
        new_user = User.objects.get(username="newbuyer")
        self.assertEqual(new_user.profile.referred_by, self.user)
        self.assertEqual(new_user.profile.referral_credit_inr, Decimal("150.00"))
        referrer_profile.refresh_from_db()
        self.assertEqual(referrer_profile.referral_credit_inr, Decimal("150.00"))
