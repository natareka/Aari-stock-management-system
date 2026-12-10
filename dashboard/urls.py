from django.urls import path
from dashboard import views

app_name = "dashboard"

urlpatterns = [
    path("", views.staff_overview, name="overview"),
    path("products/", views.staff_products, name="products"),
    path("products/create/", views.staff_product_create, name="product_create"),
    path("products/<int:pk>/edit/", views.staff_product_edit, name="product_edit"),
    path("products/<int:pk>/delete/", views.staff_product_delete, name="product_delete"),
    path("orders/", views.staff_orders, name="orders"),
    path("orders/<int:pk>/update/", views.staff_order_update, name="order_update"),
    path("bookings/", views.staff_bookings, name="bookings"),
    path("bookings/<int:pk>/update/", views.staff_booking_update, name="booking_update"),
    path("customers/", views.staff_customers, name="customers"),
    path("promotions/", views.staff_promotions, name="promotions"),
    path("logs/", views.staff_notifications_payments, name="logs"),
    path("export/<str:report_type>/", views.staff_export_csv, name="export_csv"),
    path("debug-support/", views.debug_support_dashboard, name="debug_support"),
]
