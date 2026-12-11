import hashlib
import hmac
import json
from decimal import Decimal
from django.contrib.auth.models import User
from django.test import TestCase, override_settings
from django.urls import reverse

from catalog.models import Category, Product, ProductVariant
from orders.models import Coupon, Order, PaymentAttemptLog, ShippingRule
from orders.services.razorpay_service import compute_local_sim_signature


@override_settings(
    RAZORPAY_KEY_ID="",
    RAZORPAY_KEY_SECRET="",
    EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend",
    SMS_PROVIDER="console",
)
class CheckoutAndRazorpayIntegrationTests(TestCase):
    def setUp(self):
        self.cat = Category.objects.create(name="Cotton and Silk Sarees")
        self.product = Product.objects.create(
            category=self.cat,
            name="Kanjeevaram Silk Saree",
            sku="SAR-100",
            short_description="Pure mulberry silk",
            description="Festival saree.",
            price_inr=Decimal("3000.00"),
            discount_percent=0,
            stock=5,
        )
        self.variant = ProductVariant.objects.create(
            product=self.product, size="5.5m", color_name="Crimson", stock=5
        )
        self.coupon = Coupon.objects.create(
            code="WELCOME15",
            title="Welcome 15%",
            discount_type="percent",
            value=Decimal("15.00"),
            min_order_inr=Decimal("500.00"),
            max_discount_inr=Decimal("1000.00"),
        )
        ShippingRule.objects.create(
            country="IN", flat_fee_inr=Decimal("79.00"), free_above_inr=Decimal("1499.00")
        )
        self.user = User.objects.create_user(
            username="buyer1", email="buyer1@example.com", password="Password123!"
        )

    def test_guest_cart_merges_on_login_and_completes_razorpay_verification(self):
        # 1. Guest adds item to bag
        self.client.post(
            reverse("orders:cart_add", args=[self.product.id]),
            {"variant_id": self.variant.id, "quantity": 1},
        )
        # 2. Apply coupon
        self.client.post(reverse("orders:apply_coupon"), {"coupon_code": "WELCOME15"})

        # 3. Sign in (cart should merge)
        self.client.post(
            reverse("accounts:login"),
            {"identifier": "buyer1@example.com", "password": "Password123!"},
        )

        # 4. Checkout creates order + Razorpay order id
        resp = self.client.post(
            reverse("orders:checkout"),
            {
                "shipping_full_name": "Meera Nair",
                "shipping_phone": "+919800011223",
                "shipping_address": "12 MG Road",
                "shipping_city": "Bengaluru",
                "shipping_state": "Karnataka",
                "shipping_postal_code": "560001",
                "shipping_country": "IN",
                "payment_method": "UPI",
                "upi_id": "meera@okicici",
            },
        )
        self.assertEqual(resp.status_code, 302)
        order = Order.objects.get(user=self.user)
        self.assertEqual(order.discount_inr, Decimal("450.00"))
        self.assertEqual(order.shipping_fee_inr, Decimal("0.00"))  # Free above 1499
        self.assertEqual(order.total_inr, Decimal("2550.00"))
        self.assertTrue(order.razorpay_order_id.startswith("order_sim_"))

        # 5. Tampered signature fails cleanly
        bad_resp = self.client.post(
            reverse("orders:verify_payment"),
            {
                "order_number": order.order_number,
                "razorpay_order_id": order.razorpay_order_id,
                "razorpay_payment_id": "pay_sim_bad",
                "razorpay_signature": "tampered_sig",
            },
        )
        self.assertEqual(bad_resp.status_code, 302)
        order.refresh_from_db()
        self.assertEqual(order.payment_status, "Failed")

        # 6. Valid signature confirms order & deducts stock
        pay_id = "pay_sim_valid123"
        good_sig = compute_local_sim_signature(order.razorpay_order_id, pay_id)
        good_resp = self.client.post(
            reverse("orders:verify_payment"),
            {
                "order_number": order.order_number,
                "razorpay_order_id": order.razorpay_order_id,
                "razorpay_payment_id": pay_id,
                "razorpay_signature": good_sig,
            },
        )
        self.assertEqual(good_resp.status_code, 302)
        order.refresh_from_db()
        self.product.refresh_from_db()
        self.assertEqual(order.payment_status, "Paid")
        self.assertEqual(order.status, "Confirmed")
        self.assertEqual(self.product.stock, 4)

        # 7. Customer cancels confirmed order before shipping
        cancel_resp = self.client.post(
            reverse("orders:return_cancel", args=[order.order_number]),
            {"request_type": "Cancel", "reason": "Ordered wrong size"},
        )
        self.assertEqual(cancel_resp.status_code, 302)
        order.refresh_from_db()
        self.assertEqual(order.status, "Cancelled")

    @override_settings(RAZORPAY_WEBHOOK_SECRET="whsec_test_123")
    def test_razorpay_webhook_verification(self):
        order = Order.objects.create(
            user=self.user,
            razorpay_order_id="order_live_test_99",
            shipping_full_name="Test",
            shipping_phone="+911234567890",
            shipping_address="Street",
            shipping_city="Chennai",
            shipping_postal_code="600001",
            subtotal_inr=Decimal("1000.00"),
            total_inr=Decimal("1000.00"),
        )
        payload = json.dumps(
            {
                "event": "payment.captured",
                "payload": {"payment": {"entity": {"order_id": "order_live_test_99", "id": "pay_wh_1"}}},
            }
        ).encode("utf-8")
        sig = hmac.new(b"whsec_test_123", payload, hashlib.sha256).hexdigest()

        # Invalid sig rejected
        r_bad = self.client.post(
            reverse("orders:razorpay_webhook"),
            data=payload,
            content_type="application/json",
            HTTP_X_RAZORPAY_SIGNATURE="invalid",
        )
        self.assertEqual(r_bad.status_code, 400)

        # Valid sig accepted
        r_ok = self.client.post(
            reverse("orders:razorpay_webhook"),
            data=payload,
            content_type="application/json",
            HTTP_X_RAZORPAY_SIGNATURE=sig,
        )
        self.assertEqual(r_ok.status_code, 200)
        order.refresh_from_db()
        self.assertEqual(order.payment_status, "Paid")
        self.assertTrue(PaymentAttemptLog.objects.filter(order=order, status="WEBHOOK_VERIFIED").exists())

    def test_upi_and_netbanking_validation_and_flows(self):
        self.client.login(username="buyer1", password="Password123!")
        self.client.post(
            reverse("orders:cart_add", args=[self.product.id]),
            {"variant_id": self.variant.id, "quantity": 1},
        )
        # Invalid UPI ID rejected at checkout
        r_bad_upi = self.client.post(
            reverse("orders:checkout"),
            {
                "shipping_full_name": "Meera Nair",
                "shipping_phone": "+919800011223",
                "shipping_address": "12 MG Road",
                "shipping_city": "Bengaluru",
                "shipping_state": "Karnataka",
                "shipping_postal_code": "560001",
                "shipping_country": "IN",
                "payment_method": "UPI",
                "upi_id": "not-a-valid-upi",
            },
        )
        self.assertEqual(r_bad_upi.status_code, 200)
        self.assertContains(r_bad_upi, "Invalid UPI ID format")

        # Valid Net Banking checkout & switch to UPI on payment page
        r_nb = self.client.post(
            reverse("orders:checkout"),
            {
                "shipping_full_name": "Meera Nair",
                "shipping_phone": "+919800011223",
                "shipping_address": "12 MG Road",
                "shipping_city": "Bengaluru",
                "shipping_state": "Karnataka",
                "shipping_postal_code": "560001",
                "shipping_country": "IN",
                "payment_method": "NETBANKING",
                "netbanking_bank": "HDFC",
            },
        )
        self.assertEqual(r_nb.status_code, 302)
        order = Order.objects.get(user=self.user)
        self.assertEqual(order.payment_method, "NETBANKING")
        self.assertIn("HDFC Bank", order.payment_channel_detail)

        # Invalid bank code rejected on verify_payment
        pay_id = "pay_sim_nb1"
        sig = compute_local_sim_signature(order.razorpay_order_id, pay_id)
        r_bad_bank = self.client.post(
            reverse("orders:verify_payment"),
            {
                "order_number": order.order_number,
                "payment_method": "NETBANKING",
                "bank_code": "FAKEBANK",
                "razorpay_order_id": order.razorpay_order_id,
                "razorpay_payment_id": pay_id,
                "razorpay_signature": sig,
            },
        )
        self.assertEqual(r_bad_bank.status_code, 302)
        order.refresh_from_db()
        self.assertEqual(order.payment_status, "Pending")

        # Valid bank code succeeds
        r_good_bank = self.client.post(
            reverse("orders:verify_payment"),
            {
                "order_number": order.order_number,
                "payment_method": "NETBANKING",
                "bank_code": "ICIC",
                "razorpay_order_id": order.razorpay_order_id,
                "razorpay_payment_id": pay_id,
                "razorpay_signature": sig,
            },
        )
        self.assertEqual(r_good_bank.status_code, 302)
        order.refresh_from_db()
        self.assertEqual(order.payment_status, "Paid")
        self.assertIn("ICICI Bank", order.payment_channel_detail)

    def test_cod_eligibility_validation_and_confirmation(self):
        self.client.login(username="buyer1", password="Password123!")
        self.client.post(
            reverse("orders:cart_add", args=[self.product.id]),
            {"variant_id": self.variant.id, "quantity": 1},
        )

        # Singapore rejected for COD
        r_sg = self.client.post(
            reverse("orders:checkout"),
            {
                "shipping_full_name": "Meera SG",
                "shipping_phone": "+6591234567",
                "shipping_address": "18 Buffalo Road",
                "shipping_city": "Singapore",
                "shipping_postal_code": "217877",
                "shipping_country": "SG",
                "payment_method": "COD",
            },
        )
        self.assertEqual(r_sg.status_code, 200)
        self.assertContains(r_sg, "available only for India")

        # Valid India COD order confirms immediately with COD Pending
        r_in = self.client.post(
            reverse("orders:checkout"),
            {
                "shipping_full_name": "Meera Nair",
                "shipping_phone": "+919800011223",
                "shipping_address": "12 MG Road",
                "shipping_city": "Bengaluru",
                "shipping_state": "Karnataka",
                "shipping_postal_code": "560001",
                "shipping_country": "IN",
                "payment_method": "COD",
            },
        )
        self.assertEqual(r_in.status_code, 302)
        order = Order.objects.get(user=self.user)
        self.assertEqual(order.payment_method, "COD")
        self.assertEqual(order.payment_status, "COD Pending")
        self.assertEqual(order.status, "Confirmed")
        self.assertEqual(order.cod_fee_inr, Decimal("0.00"))  # >= 2499 so COD fee waived
        self.assertTrue(PaymentAttemptLog.objects.filter(order=order, status="COD_CONFIRMED").exists())
