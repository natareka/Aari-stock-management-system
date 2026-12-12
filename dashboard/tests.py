import io
from decimal import Decimal
from unittest.mock import MagicMock, patch
from django.contrib.auth.models import User
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.urls import reverse
from PIL import Image

from bookings.models import BlouseDesignTemplate, CustomBlouseBooking
from notifications.models import NotificationLog


def dummy_png_file(name="ref.png") -> SimpleUploadedFile:
    buf = io.BytesIO()
    Image.new("RGB", (60, 60), "#6B0F2B").save(buf, format="PNG")
    return SimpleUploadedFile(name, buf.getvalue(), content_type="image/png")


class BookingAndStaffDashboardTests(TestCase):
    def setUp(self):
        self.customer = User.objects.create_user(
            username="cust", email="cust@example.com", password="Password123!"
        )
        self.staff = User.objects.create_user(
            username="staff1", email="staff1@example.com", password="Password123!", is_staff=True
        )
        self.template = BlouseDesignTemplate.objects.create(
            name="Bridal Peacock Zardosi",
            slug="bridal-peacock-zardosi",
            base_price_inr=Decimal("3500.00"),
            description="Peacock motif.",
        )

    def test_custom_blouse_booking_submission_and_tracking(self):
        self.client.login(username="cust", password="Password123!")
        resp = self.client.post(
            reverse("bookings:studio"),
            {
                "design_template": self.template.id,
                "request_mode": "quotation",
                "reference_image": dummy_png_file(),
                "fabric": "Raw Silk",
                "sleeve_pattern": "Elbow Sleeve",
                "color_preference": "Maroon & Gold",
                "bust_in": "36.0",
                "waist_in": "30.0",
                "shoulder_in": "14.5",
                "blouse_length_in": "14.0",
                "sleeve_length_in": "10.0",
                "armhole_in": "15.5",
                "front_neck_depth_in": "6.5",
                "back_neck_depth_in": "9.5",
                "custom_notes": "Include gold latkans",
            },
        )
        self.assertEqual(resp.status_code, 302)
        booking = CustomBlouseBooking.objects.get(user=self.customer)
        self.assertEqual(booking.status, "Quotation Requested")

        track_resp = self.client.get(reverse("bookings:track"), {"code": booking.booking_code})
        self.assertEqual(track_resp.status_code, 200)
        self.assertContains(track_resp, booking.booking_code)

    def test_staff_and_debug_dashboards_are_staff_only(self):
        # Non-staff user cannot access staff or debug dashboard
        self.client.login(username="cust", password="Password123!")
        r_cust = self.client.get(reverse("dashboard:debug_support"))
        self.assertEqual(r_cust.status_code, 302)

        # Staff user can access overview, debug support, and CSV export
        self.client.login(username="staff1", password="Password123!")
        r_dash = self.client.get(reverse("dashboard:overview"))
        self.assertEqual(r_dash.status_code, 200)

        r_dbg = self.client.get(reverse("dashboard:debug_support"))
        self.assertEqual(r_dbg.status_code, 200)
        self.assertContains(r_dbg, "SQLite3")
        self.assertNotContains(r_dbg, "dev-only-insecure-key")

        r_csv = self.client.get(reverse("dashboard:export_csv", args=["orders"]))
        self.assertEqual(r_csv.status_code, 200)
        self.assertIn("text/csv", r_csv["Content-Type"])

    @override_settings(STUDIO_EMAIL="owner@example.com", STUDIO_PHONE="+919876543210", SMS_PROVIDER="console")
    def test_shop_owner_alerts_logged_for_booking(self):
        self.client.login(username="cust", password="Password123!")
        self.client.post(
            reverse("bookings:studio"),
            {
                "design_template": self.template.id,
                "request_mode": "book_now",
                "fabric": "Raw Silk",
                "sleeve_pattern": "Elbow Sleeve",
                "color_preference": "Maroon & Gold",
                "bust_in": "36.0",
                "waist_in": "30.0",
                "shoulder_in": "14.5",
                "blouse_length_in": "14.0",
                "sleeve_length_in": "10.0",
                "armhole_in": "15.5",
                "front_neck_depth_in": "6.5",
                "back_neck_depth_in": "9.5",
            },
        )
        self.assertTrue(
            NotificationLog.objects.filter(channel="EMAIL", event_type="owner_new_booking_alert").exists()
        )
        self.assertTrue(
            NotificationLog.objects.filter(channel="SMS", event_type="owner_new_booking_alert").exists()
        )

    @override_settings(
        EMAIL_API_PROVIDER="brevo",
        EMAIL_API_KEY="xkeysib-test-key",
        DEFAULT_FROM_EMAIL="Aari Fashion World <owner@example.com>",
    )
    @patch("notifications.services.notification_service.requests.post")
    def test_https_email_api_brevo_mocked(self, mock_post):
        from notifications.services.notification_service import send_email_notification

        mock_resp = MagicMock()
        mock_resp.status_code = 201
        mock_post.return_value = mock_resp

        log = send_email_notification("buyer@example.com", "order_payment_confirmation", "Subject", "Body")
        self.assertEqual(log.status, "SENT")
        self.assertIn("Brevo HTTPS API", log.provider_response)
        mock_post.assert_called_once()

    @override_settings(
        SMS_PROVIDER="brevo",
        EMAIL_API_KEY="xkeysib-test-key",
        SMS_SENDER_ID="AARIFW",
    )
    @patch("notifications.services.notification_service.requests.post")
    def test_https_sms_api_brevo_mocked(self, mock_post):
        from notifications.services.notification_service import send_sms_notification

        mock_resp = MagicMock()
        mock_resp.status_code = 201
        mock_post.return_value = mock_resp

        log = send_sms_notification("+91 9597800784", "order_payment_confirmation", "Order confirmed!")
        self.assertEqual(log.status, "SENT")
        self.assertIn("Brevo SMS HTTP", log.provider_response)
        payload = mock_post.call_args.kwargs["json"]
        self.assertEqual(payload["recipient"], "919597800784")
        self.assertEqual(payload["sender"], "AARIFW")

    @override_settings(
        STUDIO_EMAIL="owner@example.com",
        STUDIO_PHONE="+919597800784",
        EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend",
        SMS_PROVIDER="console",
    )
    def test_order_html_email_with_image_and_both_sides_staff_alerts(self):
        from django.core import mail
        from catalog.models import Category, Product, ProductImage
        from orders.models import Order, OrderItem
        from notifications.services.notification_service import send_order_and_payment_notifications

        # Add phone to staff user so both owner AND staff receive email & SMS
        self.staff.profile.phone = "+919888777666"
        self.staff.profile.save()

        cat = Category.objects.create(name="Aari Blouses")
        prod = Product.objects.create(
            category=cat,
            name="Royal Zardosi Blouse",
            sku="TST-IMG-1",
            short_description="Silk blouse",
            description="Handcrafted.",
            price_inr=Decimal("1999.00"),
            stock=5,
        )
        pimg = ProductImage(product=prod, is_primary=True)
        pimg.image.save("zardosi_test.png", dummy_png_file("zardosi_test.png"), save=True)

        order = Order.objects.create(
            user=self.customer,
            status="Confirmed",
            payment_status="COD Pending",
            payment_method="COD",
            payment_channel_detail="Cash on Delivery (India)",
            shipping_full_name="Priya Customer",
            shipping_phone="+919111222333",
            shipping_address="10 Anna Salai",
            shipping_city="Chennai",
            shipping_postal_code="600002",
            shipping_country="IN",
            subtotal_inr=Decimal("1999.00"),
            total_inr=Decimal("1999.00"),
        )
        OrderItem.objects.create(
            order=order,
            product=prod,
            product_name=prod.name,
            size="36",
            color_name="Maroon",
            quantity=1,
            unit_price_inr=Decimal("1999.00"),
            line_total_inr=Decimal("1999.00"),
        )

        mail.outbox.clear()
        send_order_and_payment_notifications(order, base_url="https://shop.example.com")

        # 3 emails: customer + owner + staff1
        recipients = {m.to[0] for m in mail.outbox}
        self.assertEqual(recipients, {"cust@example.com", "owner@example.com", "staff1@example.com"})
        for m in mail.outbox:
            html_alt = next((c for c, mt in m.alternatives if mt == "text/html"), "")
            self.assertIn("https://shop.example.com/media/products/zardosi_test", html_alt)
            self.assertIn("Royal Zardosi Blouse", html_alt)

        # 3 SMS logs: customer (***2333) + owner (***0784) + staff1 (***7666)
        sms_recipients = set(
            NotificationLog.objects.filter(channel="SMS").values_list("recipient", flat=True)
        )
        self.assertEqual(sms_recipients, {"***2333", "***0784", "***7666"})
