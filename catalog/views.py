from decimal import Decimal
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.paginator import Paginator
from django.db.models import Q
from django.http import HttpRequest, HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from catalog.forms import NewsletterForm, ReviewForm
from catalog.models import (
    BannerSlide,
    Category,
    NewsletterSubscriber,
    Product,
    ProductReview,
    ProductVariant,
    WishlistItem,
)


def home(request: HttpRequest) -> HttpResponse:
    banners = BannerSlide.objects.filter(is_active=True)
    categories = Category.objects.all()
    active_products = Product.objects.filter(is_active=True).select_related("category").prefetch_related(
        "images", "variants", "reviews"
    )

    carousels = [
        {
            "id": "new-arrivals",
            "title": "New Arrivals",
            "subtitle": "Freshly crafted Aari blouses, silk weaves & everyday styles",
            "view_all": "/shop/?tag=new",
            "products": active_products.filter(is_new_arrival=True)[:10],
        },
        {
            "id": "best-sellers",
            "title": "Best Sellers",
            "subtitle": "Customer favourites loved across India & Singapore",
            "view_all": "/shop/?tag=bestseller",
            "products": active_products.filter(is_best_seller=True)[:10],
        },
        {
            "id": "aari-blouses",
            "title": "Aari-Work Designer Blouses",
            "subtitle": "Intricate zardosi, pearl, kasab & beadwork by master artisans",
            "view_all": "/shop/?category=aari-work-designer-blouses",
            "products": active_products.filter(category__slug="aari-work-designer-blouses")[:10],
        },
        {
            "id": "budget-collections",
            "title": "Budget Collections",
            "subtitle": "Everyday elegance starting under ₹999 / S$16",
            "view_all": "/shop/?tag=budget",
            "products": active_products.filter(is_budget=True)[:10],
        },
        {
            "id": "premium-bridal",
            "title": "Bridal & Premium Collections",
            "subtitle": "Heirloom Kanjeevarams, bridal maggam blouses & royal ensembles",
            "view_all": "/shop/?tag=premium",
            "products": active_products.filter(Q(is_premium=True) | Q(collection_tier="bridal"))[:10],
        },
        {
            "id": "festival-collections",
            "title": "Festival Collections",
            "subtitle": "Diwali, Pongal, Deepavali & wedding season radiance",
            "view_all": "/shop/?tag=festival",
            "products": active_products.filter(is_festival=True)[:10],
        },
        {
            "id": "special-offers",
            "title": "Special Offers & Combos",
            "subtitle": "Curated saree-blouse combos and limited-time markdowns",
            "view_all": "/shop/?tag=offers",
            "products": active_products.filter(Q(is_special_offer=True) | Q(is_combo=True) | Q(discount_percent__gte=15))[:10],
        },
        {
            "id": "sarees-churidars",
            "title": "Sarees, Churidars & Graphic Tees",
            "subtitle": "Complete ethnic & contemporary fusion wardrobe",
            "view_all": "/shop/",
            "products": active_products.exclude(category__slug="aari-work-designer-blouses")[:10],
        },
    ]

    featured_reviews = ProductReview.objects.select_related("user", "product")[:6]
    return render(
        request,
        "catalog/home.html",
        {
            "banners": banners,
            "categories": categories,
            "carousels": carousels,
            "featured_reviews": featured_reviews,
            "newsletter_form": NewsletterForm(),
        },
    )


def product_list(request: HttpRequest) -> HttpResponse:
    products = Product.objects.filter(is_active=True).select_related("category").prefetch_related(
        "images", "variants", "reviews"
    )
    categories = Category.objects.all()

    q = request.GET.get("q", "").strip()
    cat_slug = request.GET.get("category", "").strip()
    tag = request.GET.get("tag", "").strip()
    size = request.GET.get("size", "").strip()
    color = request.GET.get("color", "").strip()
    min_price = request.GET.get("min_price", "").strip()
    max_price = request.GET.get("max_price", "").strip()
    sort = request.GET.get("sort", "newest").strip()

    if q:
        products = products.filter(
            Q(name__icontains=q)
            | Q(short_description__icontains=q)
            | Q(description__icontains=q)
            | Q(fabric__icontains=q)
            | Q(category__name__icontains=q)
        )
    if cat_slug:
        products = products.filter(category__slug=cat_slug)
    if tag == "new":
        products = products.filter(is_new_arrival=True)
    elif tag == "bestseller":
        products = products.filter(is_best_seller=True)
    elif tag == "budget":
        products = products.filter(is_budget=True)
    elif tag == "premium":
        products = products.filter(Q(is_premium=True) | Q(collection_tier="bridal"))
    elif tag == "festival":
        products = products.filter(is_festival=True)
    elif tag == "offers":
        products = products.filter(Q(is_special_offer=True) | Q(is_combo=True) | Q(discount_percent__gt=0))

    if size:
        products = products.filter(variants__size__iexact=size)
    if color:
        products = products.filter(variants__color_name__iexact=color)
    if min_price:
        try:
            products = products.filter(price_inr__gte=Decimal(min_price))
        except Exception:
            pass
    if max_price:
        try:
            products = products.filter(price_inr__lte=Decimal(max_price))
        except Exception:
            pass

    products = products.distinct()

    if sort == "price_asc":
        products = products.order_by("price_inr")
    elif sort == "price_desc":
        products = products.order_by("-price_inr")
    elif sort == "discount":
        products = products.order_by("-discount_percent")
    else:
        products = products.order_by("-created_at")

    paginator = Paginator(products, 12)
    page_obj = paginator.get_page(request.GET.get("page"))

    all_sizes = ProductVariant.objects.values_list("size", flat=True).distinct().order_by("size")
    all_colors = ProductVariant.objects.values_list("color_name", flat=True).distinct().order_by("color_name")

    return render(
        request,
        "catalog/product_list.html",
        {
            "page_obj": page_obj,
            "categories": categories,
            "all_sizes": all_sizes,
            "all_colors": all_colors,
            "filters": {
                "q": q,
                "category": cat_slug,
                "tag": tag,
                "size": size,
                "color": color,
                "min_price": min_price,
                "max_price": max_price,
                "sort": sort,
            },
        },
    )


def product_detail(request: HttpRequest, slug: str) -> HttpResponse:
    product = get_object_or_404(
        Product.objects.select_related("category").prefetch_related("images", "variants", "reviews__user"),
        slug=slug,
        is_active=True,
    )
    related_products = (
        Product.objects.filter(category=product.category, is_active=True)
        .exclude(pk=product.pk)
        .prefetch_related("images")[:6]
    )

    review_form = ReviewForm()
    if request.method == "POST" and request.POST.get("action") == "submit_review":
        if not request.user.is_authenticated:
            messages.warning(request, "Please sign in to post a product review.")
            return redirect(f"/accounts/login/?next={product.get_absolute_url()}")
        review_form = ReviewForm(request.POST)
        if review_form.is_valid():
            rev = review_form.save(commit=False)
            rev.product = product
            rev.user = request.user
            try:
                from orders.models import OrderItem

                rev.is_verified_purchase = OrderItem.objects.filter(
                    order__user=request.user, product=product, order__payment_status="Paid"
                ).exists()
            except Exception:
                rev.is_verified_purchase = False
            rev.save()
            messages.success(request, "Thank you! Your review has been published.")
            return redirect(product.get_absolute_url())

    return render(
        request,
        "catalog/product_detail.html",
        {
            "product": product,
            "related_products": related_products,
            "review_form": review_form,
        },
    )


def search_suggestions(request: HttpRequest) -> JsonResponse:
    q = request.GET.get("q", "").strip()
    if len(q) < 2:
        return JsonResponse({"results": []})
    matches = (
        Product.objects.filter(is_active=True)
        .filter(Q(name__icontains=q) | Q(category__name__icontains=q))
        .select_related("category")[:6]
    )
    results = [
        {
            "name": p.name,
            "category": p.category.name,
            "price_inr": str(p.discounted_price_inr),
            "url": p.get_absolute_url(),
        }
        for p in matches
    ]
    return JsonResponse({"results": results})


@login_required
def wishlist_view(request: HttpRequest) -> HttpResponse:
    items = (
        WishlistItem.objects.filter(user=request.user)
        .select_related("product__category")
        .prefetch_related("product__images")
    )
    return render(request, "catalog/wishlist.html", {"items": items})


@login_required
@require_POST
def wishlist_toggle(request: HttpRequest, product_id: int) -> HttpResponse:
    product = get_object_or_404(Product, pk=product_id, is_active=True)
    item, created = WishlistItem.objects.get_or_create(user=request.user, product=product)
    if not created:
        item.delete()
        added = False
    else:
        added = True

    count = WishlistItem.objects.filter(user=request.user).count()
    if request.headers.get("X-Requested-With") == "XMLHttpRequest":
        return JsonResponse({"ok": True, "added": added, "wishlist_count": count})

    messages.info(
        request,
        f"{'Added to' if added else 'Removed from'} your wishlist: {product.name}",
    )
    return redirect(request.META.get("HTTP_REFERER") or product.get_absolute_url())


@require_POST
def newsletter_subscribe(request: HttpRequest) -> HttpResponse:
    form = NewsletterForm(request.POST)
    if form.is_valid():
        email = form.cleaned_data["email"].lower()
        consented = bool(form.cleaned_data.get("consented"))
        sub, created = NewsletterSubscriber.objects.update_or_create(
            email=email, defaults={"consented": consented}
        )
        msg = (
            "Subscribed! Watch your inbox for festive drops and welcome deals."
            if created
            else "Your newsletter preferences have been updated."
        )
        if request.headers.get("X-Requested-With") == "XMLHttpRequest":
            return JsonResponse({"ok": True, "message": msg})
        messages.success(request, msg)
    else:
        if request.headers.get("X-Requested-With") == "XMLHttpRequest":
            return JsonResponse({"ok": False, "message": "Please enter a valid email address."}, status=400)
        messages.error(request, "Please enter a valid email address.")
    return redirect(request.META.get("HTTP_REFERER") or "/")
