from django.urls import path
from orders import views

app_name = "orders"

urlpatterns = [
    path("cart/", views.cart_view, name="cart"),
    path("cart/add/<int:product_id>/", views.cart_add, name="cart_add"),
    path("cart/update/<int:item_id>/", views.cart_update, name="cart_update"),
    path("cart/coupon/", views.apply_coupon, name="apply_coupon"),
    path("checkout/", views.checkout_view, name="checkout"),
    path("payment/<str:order_number>/", views.payment_page, name="payment_page"),
    path("payment/<str:order_number>/switch/", views.switch_payment_method, name="switch_payment_method"),
    path("razorpay/verify/", views.verify_payment, name="verify_payment"),
    path("razorpay/failed/", views.payment_failed, name="payment_failed"),
    path("razorpay/webhook/", views.razorpay_webhook, name="razorpay_webhook"),
    path("history/", views.order_history, name="order_history"),
    path("track/<str:order_number>/", views.order_detail, name="order_detail"),
    path("return-cancel/<str:order_number>/", views.request_return_or_cancel, name="return_cancel"),
]
