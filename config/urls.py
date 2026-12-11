# commanded for by reka to fix the issue of static files(css,js) not loading in production- for solve rendering/navigation issues

# from django.conf import settings
# from django.conf.urls.static import static
# from django.contrib import admin
# from django.urls import include, path, re_path
# from django.views.static import serve

# from config import views as config_views

# urlpatterns = [
#     path("django-admin/", admin.site.urls),
#     path("accounts/", include("accounts.urls")),
#     path("orders/", include("orders.urls")),
#     path("bookings/", include("bookings.urls")),
#     path("staff-dashboard/", include("dashboard.urls")),
#     path("set-preferences/", config_views.set_preferences, name="set_preferences"),
#     path("policies/<slug:policy_slug>/", config_views.policy_page, name="policy_page"),
#     path("about/", config_views.about_page, name="about_page"),
#     path("contact/", config_views.contact_page, name="contact_page"),
#     path("", include("catalog.urls")),
# ]

# if settings.DEBUG:
#     urlpatterns += static(settings.STATIC_URL, document_root=settings.STATIC_ROOT)

# urlpatterns += [
#     re_path(r"^media/(?P<path>.*)$", serve, {"document_root": settings.MEDIA_ROOT}),
# ]

# handler404 = "config.views.custom_404"
# handler500 = "config.views.custom_500"


from django.conf import settings
from django.contrib import admin
from django.urls import include, path, re_path
from django.views.static import serve

from config import views as config_views

urlpatterns = [
    path("django-admin/", admin.site.urls),
    path("accounts/", include("accounts.urls")),
    path("orders/", include("orders.urls")),
    path("bookings/", include("bookings.urls")),
    path("staff-dashboard/", include("dashboard.urls")),
    path("set-preferences/", config_views.set_preferences, name="set_preferences"),
    path("policies/<slug:policy_slug>/", config_views.policy_page, name="policy_page"),
    path("about/", config_views.about_page, name="about_page"),
    path("contact/", config_views.contact_page, name="contact_page"),
    path("", include("catalog.urls")),
    re_path(r"^static/(?P<path>.*)$", serve, {"document_root": settings.BASE_DIR / "static"}),
    re_path(r"^media/(?P<path>.*)$", serve, {"document_root": settings.MEDIA_ROOT}),
]

handler404 = "config.views.custom_404"
handler500 = "config.views.custom_500"