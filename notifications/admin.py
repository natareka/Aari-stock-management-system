from django.contrib import admin
from notifications.models import AppErrorLog, NotificationLog


@admin.register(NotificationLog)
class NotificationLogAdmin(admin.ModelAdmin):
    list_display = ("channel", "event_type", "recipient", "status", "created_at")
    list_filter = ("channel", "status", "event_type")


@admin.register(AppErrorLog)
class AppErrorLogAdmin(admin.ModelAdmin):
    list_display = ("level", "source", "created_at")
    list_filter = ("level",)
