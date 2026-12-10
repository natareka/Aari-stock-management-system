from django.urls import path
from bookings import views

app_name = "bookings"

urlpatterns = [
    path("", views.booking_studio, name="studio"),
    path("my-bookings/", views.booking_list, name="list"),
    path("track/", views.booking_track_lookup, name="track"),
    path("<str:booking_code>/", views.booking_detail, name="detail"),
    path("<str:booking_code>/confirm/", views.booking_confirm_quote, name="confirm_quote"),
]
