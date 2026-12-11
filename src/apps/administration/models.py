"""Reference data and audit log (constitution Art. 2.4 ADM, Art. 7.5, Art. 9)."""

from django.conf import settings
from django.db import models

from apps.core.models import TimeStampedModel


class Department(TimeStampedModel):
    name = models.CharField(max_length=80, unique=True)
    code = models.SlugField(max_length=20, unique=True)
    head = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="headed_departments",
    )
    handles_complaints = models.BooleanField(default=True)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["name"]

    def __str__(self) -> str:
        return self.name


class Category(TimeStampedModel):
    name = models.CharField(max_length=50, unique=True)
    default_department = models.ForeignKey(
        Department, on_delete=models.PROTECT, related_name="categories"
    )
    always_confidential = models.BooleanField(default=False)
    allow_anonymous = models.BooleanField(default=True)
    needs_sub_label = models.BooleanField(default=False)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["name"]
        verbose_name_plural = "categories"

    def __str__(self) -> str:
        return self.name


class ServiceOffice(TimeStampedModel):
    SLOT_CHOICES = [(15, "15 min"), (20, "20 min"), (30, "30 min"), (45, "45 min")]
    name = models.CharField(max_length=60, unique=True)
    department = models.ForeignKey(Department, on_delete=models.PROTECT, related_name="offices")
    default_slot_minutes = models.PositiveSmallIntegerField(choices=SLOT_CHOICES, default=30)
    location = models.CharField(max_length=100)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["name"]

    def __str__(self) -> str:
        return self.name


class Priority(models.TextChoices):
    LOW = "LOW", "Low"
    MEDIUM = "MEDIUM", "Medium"
    HIGH = "HIGH", "High"
    CRITICAL = "CRITICAL", "Critical"


class SLARule(TimeStampedModel):
    """Response and resolution targets per priority (Art. 9.4)."""

    priority = models.CharField(max_length=10, choices=Priority.choices, unique=True)
    first_response_hours = models.PositiveIntegerField()
    resolution_hours = models.PositiveIntegerField()
    business_hours_only = models.BooleanField(default=True)
    warn_at_percent = models.PositiveSmallIntegerField(default=80)

    class Meta:
        verbose_name = "deadline rule"
        constraints = [
            models.CheckConstraint(
                condition=models.Q(warn_at_percent__gte=1, warn_at_percent__lte=99),
                name="sla_warn_between_1_99",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.get_priority_display()}: {self.first_response_hours}h / {self.resolution_hours}h"


class Holiday(TimeStampedModel):
    date = models.DateField(unique=True)
    name = models.CharField(max_length=80)

    class Meta:
        ordering = ["date"]

    def __str__(self) -> str:
        return f"{self.date:%d %b %Y} {self.name}"


class AuditLog(models.Model):
    """Append-only record of sensitive actions (Art. 7.5)."""

    class Event(models.TextChoices):
        LOGIN = "LOGIN", "Login"
        LOGIN_FAILED = "LOGIN_FAILED", "Login failed"
        LOGOUT = "LOGOUT", "Logout"
        ACCOUNT_LOCKED = "ACCOUNT_LOCKED", "Account locked"
        PASSWORD_CHANGED = "PASSWORD_CHANGED", "Password changed"
        PASSWORD_RESET = "PASSWORD_RESET", "Password reset"
        ROLE_CHANGED = "ROLE_CHANGED", "Role changed"
        USER_ACTIVATED = "USER_ACTIVATED", "User activated"
        USER_DEACTIVATED = "USER_DEACTIVATED", "User deactivated"
        STATUS_CHANGED = "STATUS_CHANGED", "Status changed"
        EXPORT = "EXPORT", "Export"
        SETTINGS_CHANGED = "SETTINGS_CHANGED", "Settings changed"

    id = models.BigAutoField(primary_key=True)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL
    )
    actor_label = models.CharField(max_length=150, blank=True)
    event = models.CharField(max_length=30, choices=Event.choices, db_index=True)
    target = models.CharField(max_length=150, blank=True)
    details = models.JSONField(default=dict, blank=True)
    ip_address = models.GenericIPAddressField(null=True, blank=True)
    user_agent = models.CharField(max_length=255, blank=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self) -> str:
        return f"{self.created_at:%Y-%m-%d %H:%M} {self.event} {self.actor_label}"

    def save(self, *args: object, **kwargs: object) -> None:
        if self.pk is not None:
            raise ValueError("Audit log entries are append-only.")
        super().save(*args, **kwargs)  # type: ignore[arg-type]

    def delete(self, *args: object, **kwargs: object) -> tuple[int, dict[str, int]]:
        raise ValueError("Audit log entries cannot be deleted.")
