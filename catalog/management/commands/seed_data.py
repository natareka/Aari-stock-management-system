import io
from decimal import Decimal
from pathlib import Path
from django.conf import settings
from django.contrib.auth.models import User
from django.core.files.base import ContentFile
from django.core.management.base import BaseCommand
from PIL import Image, ImageDraw, ImageEnhance

from accounts.models import Address, CustomerProfile
from bookings.models import BlouseDesignTemplate
from catalog.models import (
    BannerSlide,
    Category,
    Product,
    ProductImage,
    ProductReview,
    ProductVariant,
)
from orders.models import Coupon, ShippingRule

SAMPLE_DIR = Path(settings.BASE_DIR) / "static" / "sample_images"


def load_sample_image(filename: str, closeup: bool = False, tint_shift: float = 1.0) -> ContentFile | None:
    path = SAMPLE_DIR / filename
    if not path.exists():
        return None
    img = Image.open(path).convert("RGB")
    if closeup:
        w, h = img.size
        crop_box = (int(w * 0.16), int(h * 0.14), int(w * 0.84), int(h * 0.82))
        img = img.crop(crop_box).resize((w, h), Image.Resampling.LANCZOS)
    if tint_shift != 1.0:
        img = ImageEnhance.Color(img).enhance(tint_shift)
    buf = io.BytesIO()
    img.save(buf, format="JPEG", quality=88, optimize=True)
    return ContentFile(buf.getvalue())


def make_fallback_image(title: str, subtitle: str, bg_hex: str, accent_hex: str = "#D4AF37", size=(640, 800)) -> ContentFile:
    img = Image.new("RGB", size, bg_hex)
    draw = ImageDraw.Draw(img)
    w, h = size
    draw.rectangle([18, 18, w - 18, h - 18], outline=accent_hex, width=4)
    draw.rectangle([32, h - 170, w - 32, h - 42], fill="#2B0511", outline=accent_hex, width=2)
    draw.text((54, h - 142), title[:34], fill="#FFF8E7")
    draw.text((54, h - 104), subtitle[:42], fill=accent_hex)
    buf = io.BytesIO()
    img.save(buf, format="JPEG", quality=85)
    return ContentFile(buf.getvalue())


class Command(BaseCommand):
    help = "Seed Aari Fashion World with demo users, categories, products, sample photography, coupons, and shipping rules."

    def add_arguments(self, parser):
        parser.add_argument(
            "--refresh-images",
            action="store_true",
            help="Replace existing seeded banner, category, product, and template images from static/sample_images.",
        )

    def handle(self, *args, **options):
        refresh_images = bool(options.get("refresh_images"))
        self.stdout.write("Seeding Aari Fashion World database...")

        # 1. Users
        admin_user, created = User.objects.get_or_create(
            username="admin_aari",
            defaults={
                "email": "staff@aarifashionworld.example",
                "first_name": "Kavya",
                "last_name": "Admin",
                "is_staff": True,
                "is_superuser": True,
            },
        )
        if created:
            admin_user.set_password("AdminPass123!")
            admin_user.save()

        customer, c_created = User.objects.get_or_create(
            username="priya_sharma",
            defaults={
                "email": "priya@example.com",
                "first_name": "Priya",
                "last_name": "Sharma",
            },
        )
        if c_created:
            customer.set_password("CustomerPass123!")
            customer.save()
            prof, _ = CustomerProfile.objects.get_or_create(user=customer)
            prof.phone = "+919876543210"
            prof.preferred_market = "IN"
            prof.preferred_currency = "INR"
            prof.referral_credit_inr = Decimal("200.00")
            prof.save()
            Address.objects.create(
                user=customer,
                full_name="Priya Sharma",
                phone="+919876543210",
                address_line_1="24 Cathedral Road",
                city="Chennai",
                state="Tamil Nadu",
                postal_code="600086",
                country="IN",
                is_default=True,
            )

        # 2. Categories (8 requested categories)
        category_specs = [
            ("Aari-Work Designer Blouses", "Hand-embroidered bridal & festive Aari blouses", "#6B0F2B", "aari_blouse_maroon.jpg"),
            ("Ready-Made Blouses", "Tailored padded stretch & silk blouses ready to wear", "#8E1D3F", "readymade_blouse_gold.jpg"),
            ("Custom Blouse Designs", "Bespoke Aari templates tailored to your measurements", "#580B22", "custom_aari_hoop.jpg"),
            ("Churidars and Salwar Suits", "Anarkali, straight-cut & festive salwar sets", "#1B4D3E", "churidar_anarkali_maroon.jpg"),
            ("Cotton and Silk Sarees", "Kanjeevaram, Banarasi & breathable handloom cottons", "#7A2030", "kanjeevaram_silk_saree.jpg"),
            ("Printed Sarees", "Floral georgette, kalamkari & digital printed drapes", "#2F3E66", "printed_saree_floral.jpg"),
            ("Printed T-Shirts", "Heritage motif & everyday cotton graphic tees", "#3B2F2F", "printed_tshirt_ethnic.jpg"),
            ("Bridal and Premium Collections", "Heirloom zardosi couture for weddings & receptions", "#4A071A", "bridal_combo_couture.jpg"),
        ]
        cat_map = {}
        for idx, (name, desc, color, img_name) in enumerate(category_specs):
            cat, _ = Category.objects.get_or_create(
                name=name,
                defaults={"description": desc, "display_order": idx, "is_featured": True},
            )
            if refresh_images or not cat.image:
                if cat.image:
                    cat.image.delete(save=False)
                sample = load_sample_image(img_name) or make_fallback_image(name, "Curated Collection", color, size=(420, 420))
                cat.image.save(f"cat_{idx}.jpg", sample, save=True)
            cat_map[name] = cat

        # 3. Banners
        banner_specs = [
            (
                "Royal Bridal Aari Couture 2026",
                "Intricate hand-worked zardosi, pearl & maggam blouses paired with pure Kanjeevaram silks.",
                "Bridal Edit",
                "Shop Bridal Aari",
                "/shop/?tag=premium",
                "#6B0F2B",
                "banner_0.jpg",
            ),
            (
                "Festival Celebration Sale — Up to 30% Off",
                "Use code FESTIVE20 on Diwali & Deepavali sarees, churidars, and festive combos.",
                "Festival Offer",
                "Explore Festival Drop",
                "/shop/?tag=festival",
                "#4B1438",
                "banner_1.jpg",
            ),
            (
                "Budget Ethnic Elegance Under ₹999",
                "Daily-wear printed sarees, ready-made blouses & heritage graphic tees shipped to India & Singapore.",
                "Budget Picks",
                "Shop Under ₹999",
                "/shop/?tag=budget",
                "#1E4D3B",
                "banner_2.jpg",
            ),
        ]
        if refresh_images:
            for b in BannerSlide.objects.all():
                if b.image:
                    b.image.delete(save=False)
            BannerSlide.objects.all().delete()

        if not BannerSlide.objects.exists():
            for idx, (title, sub, badge, cta_lbl, cta_url, color, img_name) in enumerate(banner_specs):
                b = BannerSlide.objects.create(
                    title=title,
                    subtitle=sub,
                    badge_text=badge,
                    cta_label=cta_lbl,
                    cta_url=cta_url,
                    display_order=idx,
                    is_active=True,
                )
                sample = load_sample_image(img_name) or make_fallback_image(title, badge, color, size=(840, 560))
                b.image.save(f"banner_{idx}.jpg", sample, save=True)

        # 4. Sample Products (16 items covering all categories & carousels)
        product_specs = [
            ("AFW-AB-001", "Royal Maroon Peacock Zardosi Aari Blouse", "Aari-Work Designer Blouses", 3499, 15, "bridal", True, True, False, True, True, False, False, "#6B0F2B", "Pure Raw Silk", "aari_blouse_maroon.jpg", 1.0, [("36", "Royal Maroon", "#6B0F2B"), ("38", "Royal Maroon", "#6B0F2B"), ("40", "Antique Gold", "#B5891C")]),
            ("AFW-AB-002", "Emerald Temple Kasab Handwork Blouse", "Aari-Work Designer Blouses", 2899, 10, "premium", True, False, False, True, True, False, False, "#184E3B", "Silk Blend", "custom_aari_hoop.jpg", 1.15, [("34", "Emerald Green", "#184E3B"), ("36", "Emerald Green", "#184E3B"), ("38", "Deep Maroon", "#6B0F2B")]),
            ("AFW-RB-003", "Padded Gold Brocade Ready-Made Blouse", "Ready-Made Blouses", 899, 20, "budget", False, True, True, False, True, True, False, "#8C5B12", "Banarasi Brocade", "readymade_blouse_gold.jpg", 1.0, [("34", "Antique Gold", "#D4AF37"), ("36", "Antique Gold", "#D4AF37"), ("38", "Ruby Red", "#8E1D3F")]),
            ("AFW-RB-004", "Stretch Velvet Boat-Neck Ready Blouse", "Ready-Made Blouses", 799, 15, "budget", True, True, True, False, False, False, False, "#5A1228", "Micro Velvet", "aari_blouse_maroon.jpg", 0.85, [("32", "Wine Maroon", "#5A1228"), ("36", "Black", "#1D1D1F"), ("40", "Navy", "#1D2D50")]),
            ("AFW-CB-005", "Custom Bridal Maggam Lotus Blouse Package", "Custom Blouse Designs", 4999, 10, "bridal", True, True, False, True, True, False, False, "#4F0A22", "Pure Kanjeevaram Silk", "custom_aari_hoop.jpg", 1.0, [("Custom Fit", "Custom Shade", "#6B0F2B")]),
            ("AFW-CB-006", "Custom Pastel Pearl Scallop Blouse", "Custom Blouse Designs", 2699, 12, "premium", True, False, False, True, False, False, False, "#7B3A4D", "Silk Organza", "readymade_blouse_gold.jpg", 0.9, [("Custom Fit", "Rose Gold", "#B76E79")]),
            ("AFW-CH-007", "Maroon & Gold Banarasi Anarkali Churidar", "Churidars and Salwar Suits", 2499, 25, "premium", True, True, False, True, True, True, False, "#6B0F2B", "Chanderi Silk", "churidar_anarkali_maroon.jpg", 1.0, [("M", "Maroon Gold", "#6B0F2B"), ("L", "Maroon Gold", "#6B0F2B"), ("XL", "Teal Gold", "#165B63")]),
            ("AFW-CH-008", "Everyday Indigo Block-Print Cotton Salwar", "Churidars and Salwar Suits", 949, 15, "budget", False, True, True, False, False, True, False, "#243B67", "Pure Mul Cotton", "churidar_anarkali_maroon.jpg", 0.8, [("S", "Indigo", "#243B67"), ("M", "Indigo", "#243B67"), ("L", "Mustard", "#C28B1E")]),
            ("AFW-CS-009", "Kanjeevaram Zari Border Silk Saree", "Cotton and Silk Sarees", 6499, 18, "bridal", True, True, False, True, True, False, False, "#700E2A", "Pure Mulberry Silk", "kanjeevaram_silk_saree.jpg", 1.0, [("5.5m + Blouse", "Crimson Gold", "#700E2A"), ("5.5m + Blouse", "Peacock Blue", "#134B6A")]),
            ("AFW-CS-010", "Chettinad Handloom Cotton Saree", "Cotton and Silk Sarees", 899, 10, "budget", False, True, True, False, False, False, False, "#7E2E1F", "100% Combed Cotton", "kanjeevaram_silk_saree.jpg", 0.78, [("5.5m + Blouse", "Temple Rust", "#7E2E1F"), ("5.5m + Blouse", "Mustard Maroon", "#B37A16")]),
            ("AFW-PS-011", "Kalamkari Floral Georgette Printed Saree", "Printed Sarees", 979, 22, "budget", True, True, True, False, True, True, False, "#2A3D66", "Soft Georgette", "printed_saree_floral.jpg", 1.0, [("5.5m + Blouse", "Midnight Floral", "#2A3D66"), ("5.5m + Blouse", "Wine Floral", "#6B0F2B")]),
            ("AFW-PS-012", "Organza Digital Rose Printed Saree", "Printed Sarees", 1599, 15, "standard", True, False, False, False, True, False, False, "#88324F", "Feather Organza", "printed_saree_floral.jpg", 1.15, [("5.5m + Blouse", "Blush Maroon", "#88324F")]),
            ("AFW-PT-013", "Aari Mandala Gold Foil Printed T-Shirt", "Printed T-Shirts", 549, 20, "budget", True, True, True, False, False, True, False, "#2C1820", "180 GSM Combed Cotton", "printed_tshirt_ethnic.jpg", 1.0, [("S", "Wine", "#6B0F2B"), ("M", "Wine", "#6B0F2B"), ("L", "Charcoal", "#2A2A2E")]),
            ("AFW-PT-014", "Ethnic Peacock Minimalist Graphic Tee", "Printed T-Shirts", 499, 10, "budget", False, False, True, False, False, False, False, "#1C3144", "100% Cotton Jersey", "printed_tshirt_ethnic.jpg", 0.82, [("M", "Navy", "#1C3144"), ("L", "Cream", "#E8DFD1")]),
            ("AFW-BR-015", "Grand Bridal Saree + Aari Blouse Combo", "Bridal and Premium Collections", 8499, 25, "bridal", True, True, False, True, True, True, True, "#5C0922", "Kanjeevaram & Raw Silk", "bridal_combo_couture.jpg", 1.0, [("36", "Bridal Maroon", "#5C0922"), ("38", "Bridal Maroon", "#5C0922")]),
            ("AFW-BR-016", "Festive Silk Saree & Brocade Blouse Combo", "Bridal and Premium Collections", 2799, 28, "premium", False, True, False, True, True, True, True, "#7F1734", "Art Silk & Brocade", "bridal_combo_couture.jpg", 1.12, [("Free Size", "Ruby Gold", "#7F1734")]),
        ]

        for spec in product_specs:
            (
                sku, name, cat_name, price, disc, tier,
                is_new, is_best, is_budg, is_prem, is_fest, is_spec, is_combo,
                bg_hex, fabric, img_name, tint_shift, variants
            ) = spec
            prod, p_created = Product.objects.get_or_create(
                sku=sku,
                defaults={
                    "category": cat_map[cat_name],
                    "name": name,
                    "short_description": f"{fabric} craftsmanship tailored for India & Singapore wardrobes.",
                    "description": f"Experience authentic craftsmanship with {name}. Designed in {fabric} with attention to comfort, drape, and enduring festive appeal.",
                    "fabric": fabric,
                    "price_inr": Decimal(str(price)),
                    "discount_percent": disc,
                    "stock": 25,
                    "collection_tier": tier,
                    "is_new_arrival": is_new,
                    "is_best_seller": is_best,
                    "is_budget": is_budg,
                    "is_premium": is_prem,
                    "is_festival": is_fest,
                    "is_special_offer": is_spec,
                    "is_combo": is_combo,
                },
            )
            if refresh_images or p_created:
                if refresh_images:
                    for old_img in prod.images.all():
                        if old_img.image:
                            old_img.image.delete(save=False)
                    prod.images.all().delete()

                img1 = ProductImage(product=prod, alt_text=name, is_primary=True, display_order=0)
                s1 = load_sample_image(img_name, closeup=False, tint_shift=tint_shift) or make_fallback_image(name, f"{fabric} • ₹{price}", bg_hex)
                img1.image.save(f"{sku.lower()}_1.jpg", s1, save=True)

                img2 = ProductImage(product=prod, alt_text=f"{name} Detail", is_primary=False, display_order=1)
                s2 = load_sample_image(img_name, closeup=True, tint_shift=tint_shift) or make_fallback_image(f"{name} (Close-up)", "Intricate Finish & Texture", "#3A0817")
                img2.image.save(f"{sku.lower()}_2.jpg", s2, save=True)

            if p_created or not prod.variants.exists():
                for sz, col, chex in variants:
                    ProductVariant.objects.get_or_create(
                        product=prod, size=sz, color_name=col, defaults={"color_hex": chex, "stock": 15}
                    )

        # 5. Custom Blouse Templates
        design_specs = [
            ("Bridal Peacock Zardosi", "bridal-peacock-zardosi", "Bridal Aari", 3899, 12, "Grand peacock motif on sleeves and back neckline with gold zardosi, French knots, and pearls.", "#6B0F2B", "aari_blouse_maroon.jpg"),
            ("Temple Border Kasab", "temple-border-kasab", "Heritage Silk", 2499, 9, "Classic temple gopuram borders in antique gold kasab threadwork.", "#7F1734", "custom_aari_hoop.jpg"),
            ("Royal Mirror & Cutdana", "royal-mirror-cutdana", "Party Couture", 2999, 10, "Hand-stitched glass mirrors framed with cutdana beads for reception evenings.", "#4B1438", "bridal_combo_couture.jpg"),
            ("Minimal Pearl Floral", "minimal-pearl-floral", "Everyday Chic", 1799, 7, "Delicate scattered pearl buds and scalloped neckline for effortless festive wear.", "#1B4D3E", "readymade_blouse_gold.jpg"),
        ]
        for idx, (name, slug, style, price, days, desc, color, img_name) in enumerate(design_specs):
            tpl, t_created = BlouseDesignTemplate.objects.get_or_create(
                slug=slug,
                defaults={
                    "name": name,
                    "style_category": style,
                    "base_price_inr": Decimal(str(price)),
                    "estimated_days": days,
                    "description": desc,
                },
            )
            if refresh_images or t_created or not tpl.preview_image:
                if tpl.preview_image:
                    tpl.preview_image.delete(save=False)
                sample = load_sample_image(img_name) or make_fallback_image(name, f"{style} • From ₹{price}", color, size=(520, 420))
                tpl.preview_image.save(f"design_{idx}.jpg", sample, save=True)

        # 6. Coupons & Shipping Rules
        Coupon.objects.get_or_create(
            code="WELCOME15",
            defaults={
                "title": "15% Welcome Offer for New Shoppers",
                "discount_type": "percent",
                "value": Decimal("15.00"),
                "min_order_inr": Decimal("500.00"),
                "max_discount_inr": Decimal("1200.00"),
                "is_welcome_coupon": True,
            },
        )
        Coupon.objects.get_or_create(
            code="FESTIVE20",
            defaults={
                "title": "20% Festival Celebration Discount",
                "discount_type": "percent",
                "value": Decimal("20.00"),
                "min_order_inr": Decimal("1500.00"),
                "max_discount_inr": Decimal("2000.00"),
                "is_festival": True,
            },
        )
        Coupon.objects.get_or_create(
            code="COMBO300",
            defaults={
                "title": "Flat ₹300 Off Combos & Bridal",
                "discount_type": "fixed",
                "value": Decimal("300.00"),
                "min_order_inr": Decimal("2000.00"),
                "max_discount_inr": Decimal("300.00"),
            },
        )

        ShippingRule.objects.get_or_create(
            country="IN",
            defaults={
                "flat_fee_inr": Decimal("79.00"),
                "free_above_inr": Decimal("1499.00"),
                "estimated_days": "3–6 business days",
            },
        )
        ShippingRule.objects.get_or_create(
            country="SG",
            defaults={
                "flat_fee_inr": Decimal("750.00"),
                "free_above_inr": Decimal("5000.00"),
                "estimated_days": "5–8 business days",
            },
        )

        # 7. Seed Reviews
        if not ProductReview.objects.exists():
            first_prod = Product.objects.first()
            second_prod = Product.objects.order_by("id").last()
            if first_prod:
                ProductReview.objects.create(
                    product=first_prod,
                    user=customer,
                    rating=5,
                    title="Authentic handloom & royal Aari finish!",
                    comment="The maroon and antique gold embroidery matched my Kanjeevaram saree effortlessly. Arrived neatly packed.",
                    is_verified_purchase=True,
                )
            if second_prod and second_prod != first_prod:
                ProductReview.objects.create(
                    product=second_prod,
                    user=customer,
                    rating=5,
                    title="Great value combo for wedding gifting",
                    comment="Ordered with WELCOME15 coupon and delivery was super smooth.",
                    is_verified_purchase=True,
                )

        self.stdout.write(self.style.SUCCESS("Seed data populated successfully!"))
