# Aari Fashion World — Complete Django E-Commerce Platform

A responsive, full-stack fashion e-commerce platform built with **Python Django**, **SQLite**, **HTML5/CSS3/JavaScript**, **Razorpay Checkout**, **SMTP Email**, and a **Configurable SMS API provider**, themed in **Royal Maroon & Antique Gold** for **India (₹ INR)** and **Singapore (S$ SGD)** markets.

> **Integration Status Notice:** By default, Razorpay runs in **Test/Local Simulator mode**, Email uses Django's **Console backend**, and SMS uses the **Console provider** until you configure real sandbox/live credentials in `.env` and test them against your provider accounts.

---

## Key Features

- **Sign In & Accounts (`accounts/`):**
  - Sign in via **email or username** (both instant modal and `/accounts/login/`)
  - Customer registration with **referral code rewards**, **India/Singapore market preference**, and **Email/SMS marketing consent**
  - Saved delivery addresses, referral wallet credit, and password reset flow
- **Storefront & Catalogue (`catalog/`):**
  - Automatic + manual + mobile-swipe Hero Banner Carousel
  - 8 Categories: Aari-Work Designer Blouses, Ready-Made Blouses, Custom Blouse Designs, Churidars & Salwar Suits, Cotton & Silk Sarees, Printed Sarees, Printed T-Shirts, Bridal & Premium Collections
  - 8 Independent Product Carousels (New Arrivals, Best Sellers, Aari Blouses, Budget Collections, Bridal & Premium, Festival Collections, Special Offers & Combos, Sarees/Churidars/Tees)
  - Live search autocomplete, price/size/colour/category filters, multi-image gallery, wishlist, verified reviews, newsletter subscription, and live `₹ INR` / `S$ SGD` currency switcher
- **Cart, Checkout & Razorpay (`orders/`):**
  - Guest cart auto-merges into customer cart upon Sign In
  - Coupons (`WELCOME15`, `FESTIVE20`, `COMBO300`), referral credit, and India/Singapore free-shipping rules
  - Server-side Razorpay order creation, HMAC-SHA256 payment signature verification, webhook verification (`/orders/razorpay/webhook/`), failed-payment logging, order tracking timeline, and Return/Cancellation workflow
- **Custom Blouse Booking Studio (`bookings/`):**
  - Signature Aari templates, secure reference image upload, fabric & sleeve selector, 8-point tailoring measurements, quotation request or direct booking, and booking tracker (`/bookings/track/`)
- **Email & SMS Notifications (`notifications/`):**
  - Registration, order & payment confirmation, shipping alerts, custom booking confirmation, and consent-gated new collection / promo blasts
- **Staff Admin & Debug Support Dashboards (`dashboard/`):**
  - Protected staff dashboard (`/staff-dashboard/`) with Product CRUD, multiple image upload, variant/inventory management, order/booking updates, coupon & promo manager, payment/notification logs, sales reports, and CSV exports
  - Protected Debug & Support Dashboard (`/staff-dashboard/debug-support/`) with DB health check, application error logs, failed payments, and failed email/SMS logs (secrets are never exposed)

---

## Project Structure

- `config/` — Django `settings.py`, `urls.py`, `views.py` (currency/market switcher, policy pages, error handlers)
- `accounts/` — `CustomerProfile`, `Address`, email/username sign-in, registration, referral codes
- `catalog/` — `Category`, `Product`, `ProductImage`, `ProductVariant`, `ProductReview`, `WishlistItem`, `BannerSlide`, `NewsletterSubscriber`, currency template tags, `seed_data` command
- `orders/` — `Cart`, `CartItem`, `Coupon`, `ShippingRule`, `Order`, `OrderItem`, `OrderStatusHistory`, `PaymentAttemptLog`, `ReturnCancellationRequest`, Razorpay & cart services
- `bookings/` — `BlouseDesignTemplate`, `CustomBlouseBooking`, image upload validation
- `notifications/` — `NotificationLog`, `AppErrorLog`, SMTP & configurable SMS (`console`, `twilio`, `msg91`, `webhook`) service
- `dashboard/` — Staff Operations Dashboard & Debug/Support Diagnostics
- `templates/` & `static/` — Maroon & Gold responsive UI, CSS animations, carousel/AJAX JS

---

## Installation & Running Locally

### Windows 10 / 11 (PowerShell)

```powershell
cd aari_fashion_world
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item .env.example .env
python manage.py makemigrations
python manage.py migrate
python manage.py seed_data
python manage.py runserver
```

### macOS / Linux (Terminal)

```bash
cd aari_fashion_world
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
python manage.py makemigrations
python manage.py migrate
python manage.py seed_data
python manage.py runserver
```

Open **http://127.0.0.1:8000/** in your browser.

---

## Demo Accounts (Seeded by `seed_data`)

- **Staff / Admin Account:** `admin_aari` (or `staff@aarifashionworld.example`) / `AdminPass123!`
  - Staff Dashboard: `http://127.0.0.1:8000/staff-dashboard/`
  - Debug & Support: `http://127.0.0.1:8000/staff-dashboard/debug-support/`
  - Django Admin: `http://127.0.0.1:8000/django-admin/`
- **Demo Customer Account:** `priya_sharma` (or `priya@example.com`) / `CustomerPass123!`
- **Demo Coupons:** `WELCOME15`, `FESTIVE20`, `COMBO300`

---

## Configuring Razorpay Test Mode, SMTP Email & SMS

Edit `.env`:
1. **Razorpay:** Set `RAZORPAY_KEY_ID=rzp_test_...`, `RAZORPAY_KEY_SECRET=...`, and `RAZORPAY_WEBHOOK_SECRET=...`. Never place secret keys in frontend templates or JavaScript.
2. **SMTP Email:** Set `EMAIL_BACKEND=django.core.mail.backends.smtp.EmailBackend`, `EMAIL_HOST`, `EMAIL_PORT=587`, `EMAIL_USE_TLS=True`, `EMAIL_HOST_USER`, and `EMAIL_HOST_PASSWORD`.
3. **SMS Provider:** Set `SMS_PROVIDER` to `twilio`, `msg91`, or `webhook` along with the corresponding keys in `.env`.

---

## Running Tests

```bash
python manage.py test
```
