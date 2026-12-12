from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.http import HttpRequest, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from bookings.forms import CustomBlouseBookingForm
from bookings.models import BlouseDesignTemplate, CustomBlouseBooking


def booking_studio(request: HttpRequest) -> HttpResponse:
    designs = BlouseDesignTemplate.objects.filter(is_active=True)
    initial = {}
    template_slug = request.GET.get("design")
    if template_slug:
        tpl = designs.filter(slug=template_slug).first()
        if tpl:
            initial["design_template"] = tpl

    form = CustomBlouseBookingForm(initial=initial)
    if request.method == "POST":
        if not request.user.is_authenticated:
            messages.warning(request, "Please sign in to submit your custom Aari blouse booking.")
            return redirect("/accounts/login/?next=/bookings/")
        form = CustomBlouseBookingForm(request.POST, request.FILES)
        if form.is_valid():
            booking = form.save(commit=False)
            booking.user = request.user
            if booking.design_template:
                booking.quoted_price_inr = booking.design_template.base_price_inr
            if booking.request_mode == "book_now":
                booking.status = "Confirmed"
            else:
                booking.status = "Quotation Requested"
            booking.save()

            try:
                from notifications.services.notification_service import send_booking_notifications

                base_url = request.build_absolute_uri("/").rstrip("/")
                send_booking_notifications(booking, base_url=base_url)
            except Exception:
                pass

            messages.success(
                request,
                f"Booking {booking.booking_code} submitted! Track progress anytime in My Bookings.",
            )
            return redirect("bookings:detail", booking_code=booking.booking_code)

    return render(
        request,
        "bookings/studio.html",
        {"designs": designs, "form": form},
    )


@login_required
def booking_list(request: HttpRequest) -> HttpResponse:
    bookings = CustomBlouseBooking.objects.filter(user=request.user).select_related("design_template")
    return render(request, "bookings/list.html", {"bookings": bookings})


@login_required
def booking_detail(request: HttpRequest, booking_code: str) -> HttpResponse:
    booking = get_object_or_404(
        CustomBlouseBooking.objects.select_related("design_template"),
        booking_code=booking_code,
        user=request.user,
    )
    return render(request, "bookings/detail.html", {"booking": booking})


@login_required
@require_POST
def booking_confirm_quote(request: HttpRequest, booking_code: str) -> HttpResponse:
    booking = get_object_or_404(CustomBlouseBooking, booking_code=booking_code, user=request.user)
    if booking.status in {"Quotation Requested", "Quoted"}:
        booking.status = "Confirmed"
        booking.save(update_fields=["status"])
        try:
            from notifications.services.notification_service import send_booking_quote_confirmed_notifications

            send_booking_quote_confirmed_notifications(booking)
        except Exception:
            pass
        messages.success(request, f"Quotation confirmed for {booking.booking_code}. Our artisans will begin shortly!")
    return redirect("bookings:detail", booking_code=booking.booking_code)


def booking_track_lookup(request: HttpRequest) -> HttpResponse:
    code = (request.GET.get("code") or "").strip().upper()
    booking = None
    not_found = False
    if code:
        qs = CustomBlouseBooking.objects.select_related("design_template")
        if request.user.is_authenticated and not request.user.is_staff:
            booking = qs.filter(booking_code=code, user=request.user).first()
        elif request.user.is_staff:
            booking = qs.filter(booking_code=code).first()
        else:
            booking = qs.filter(booking_code=code).first()
        if not booking:
            not_found = True
    return render(
        request,
        "bookings/track.html",
        {"code": code, "booking": booking, "not_found": not_found},
    )
