from django.db import models


class NotificationLog(models.Model):
    CHANNELS = [
        ("EMAIL", "Email"),
        ("SMS", "SMS"),
    ]
    STATUS_CHOICES = [
        ("SENT", "Sent"),
        ("SIMULATED", "Console / Dev Logged"),
        ("FAILED", "Failed"),
        ("SKIPPED", "Skipped (No Consent/Contact)"),
    ]

    channel = models.CharField(max_length=10, choices=CHANNELS)
    recipient = models.CharField(max_length=160)
    event_type = models.CharField(max_length=60)
    subject = models.CharField(max_length=200, blank=True)
    message_preview = models.TextField(blank=True)
    status = models.CharField(max_length=16, choices=STATUS_CHOICES, default="SIMULATED")
    provider_response = models.CharField(max_length=255, blank=True)
    error_message = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self) -> str:
        return f"[{self.channel}] {self.event_type} -> {self.recipient} ({self.status})"


class AppErrorLog(models.Model):
    LEVELS = [
        ("INFO", "Info"),
        ("WARNING", "Warning"),
        ("ERROR", "Error"),
        ("CRITICAL", "Critical"),
    ]

    level = models.CharField(max_length=12, choices=LEVELS, default="ERROR")
    source = models.CharField(max_length=120)
    message = models.TextField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self) -> str:
        return f"{self.level} @ {self.source}"
