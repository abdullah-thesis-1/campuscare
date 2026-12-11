"""Complaint lifecycle models (constitution Art. 8.2, Art. 9.2-9.4, Art. 9.7)."""

from django.conf import settings
from django.db import models

from apps.administration.models import Category, Department, Priority
from apps.core.models import TimeStampedModel


class Status(models.TextChoices):
    SUBMITTED = "SUBMITTED", "Submitted"
    ASSIGNED = "ASSIGNED", "Assigned"
    IN_PROGRESS = "IN_PROGRESS", "In progress"
    ON_HOLD = "ON_HOLD", "On hold"
    RESOLVED = "RESOLVED", "Resolved"
    CLOSED = "CLOSED", "Closed"
    REOPENED = "REOPENED", "Reopened"
    REJECTED = "REJECTED", "Rejected"


OPEN_STATUSES = [
    Status.SUBMITTED,
    Status.ASSIGNED,
    Status.IN_PROGRESS,
    Status.ON_HOLD,
    Status.RESOLVED,
    Status.REOPENED,
]
FINAL_STATUSES = [Status.CLOSED, Status.REJECTED]


class ReferenceCounter(models.Model):
    """Gap-free yearly counters for human-readable numbers such as CMP-2026-000123."""

    key = models.CharField(max_length=20, primary_key=True)
    value = models.PositiveIntegerField(default=0)

    def __str__(self) -> str:
        return f"{self.key}={self.value}"


class Complaint(TimeStampedModel):
    reference_no = models.CharField(max_length=20, unique=True, editable=False)
    student = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="complaints"
    )
    title = models.CharField(max_length=100)
    description = models.TextField(max_length=2000)
    category = models.ForeignKey(Category, on_delete=models.PROTECT, related_name="complaints")
    other_label = models.CharField(max_length=50, blank=True)
    priority = models.CharField(max_length=10, choices=Priority.choices, default=Priority.MEDIUM)
    location = models.CharField(max_length=100, blank=True)
    is_confidential = models.BooleanField(default=False)
    is_anonymous = models.BooleanField(default=False)

    status = models.CharField(
        max_length=12, choices=Status.choices, default=Status.SUBMITTED, db_index=True
    )
    department = models.ForeignKey(Department, on_delete=models.PROTECT, related_name="complaints")
    assignee = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="assigned_complaints",
    )

    # SLA (Art. 9.4). Due dates are recalculated after ON_HOLD time.
    first_response_due = models.DateTimeField()
    resolution_due = models.DateTimeField()
    first_responded_at = models.DateTimeField(null=True, blank=True)
    on_hold_since = models.DateTimeField(null=True, blank=True)
    paused_seconds = models.PositiveIntegerField(default=0)
    sla_warned = models.BooleanField(default=False)
    sla_breached = models.BooleanField(default=False, db_index=True)
    escalation_level = models.PositiveSmallIntegerField(default=0)

    resolution_note = models.TextField(max_length=1000, blank=True)
    resolved_at = models.DateTimeField(null=True, blank=True)
    closed_at = models.DateTimeField(null=True, blank=True)
    close_reason = models.CharField(max_length=500, blank=True)
    reopen_count = models.PositiveSmallIntegerField(default=0)

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["department", "status"]),
            models.Index(fields=["student", "status"]),
            models.Index(fields=["assignee", "status"]),
        ]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(reopen_count__lte=2), name="complaint_max_two_reopens"
            ),
        ]

    def __str__(self) -> str:
        return f"{self.reference_no} {self.title}"

    @property
    def is_open(self) -> bool:
        return self.status not in FINAL_STATUSES

    @property
    def category_label(self) -> str:
        if self.other_label:
            return f"{self.category.name}: {self.other_label}"
        return self.category.name


class ComplaintStatusHistory(models.Model):
    """One row per transition (Art. 9.3). Append-only."""

    complaint = models.ForeignKey(Complaint, on_delete=models.CASCADE, related_name="history")
    from_status = models.CharField(max_length=12, choices=Status.choices, blank=True)
    to_status = models.CharField(max_length=12, choices=Status.choices)
    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL
    )
    note = models.CharField(max_length=1000, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["created_at", "id"]
        verbose_name_plural = "complaint status history"

    def __str__(self) -> str:
        return f"{self.complaint_id}: {self.from_status or 'new'} -> {self.to_status}"


class ComplaintComment(TimeStampedModel):
    complaint = models.ForeignKey(Complaint, on_delete=models.CASCADE, related_name="comments")
    author = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    body = models.TextField(max_length=1000)
    is_internal = models.BooleanField(default=False, help_text="Visible to staff only.")

    class Meta:
        ordering = ["created_at"]

    def __str__(self) -> str:
        return f"Comment on {self.complaint_id}"


def attachment_path(instance: "ComplaintAttachment", filename: str) -> str:
    return f"complaints/{instance.complaint_id}/{instance.id}{_ext(filename)}"


def _ext(filename: str) -> str:
    dot = filename.rfind(".")
    return filename[dot:].lower() if dot != -1 else ""


class ComplaintAttachment(TimeStampedModel):
    complaint = models.ForeignKey(Complaint, on_delete=models.CASCADE, related_name="attachments")
    file = models.FileField(upload_to=attachment_path)
    original_name = models.CharField(max_length=150)
    size_bytes = models.PositiveIntegerField()
    content_type = models.CharField(max_length=50)

    def __str__(self) -> str:
        return self.original_name


class ComplaintFeedback(TimeStampedModel):
    complaint = models.OneToOneField(Complaint, on_delete=models.CASCADE, related_name="feedback")
    rating = models.PositiveSmallIntegerField()
    comment = models.CharField(max_length=500, blank=True)

    class Meta:
        constraints = [
            models.CheckConstraint(
                condition=models.Q(rating__gte=1, rating__lte=5), name="feedback_rating_1_5"
            ),
        ]

    def __str__(self) -> str:
        return f"{self.rating}/5 for {self.complaint_id}"


class AIPrediction(TimeStampedModel):
    """Every AI suggestion is stored for accuracy reporting (Art. 9.7)."""

    class Kind(models.TextChoices):
        CATEGORY = "CATEGORY", "Category"
        PRIORITY = "PRIORITY", "Priority"
        DUPLICATE = "DUPLICATE", "Duplicate check"

    complaint = models.ForeignKey(
        Complaint, null=True, blank=True, on_delete=models.SET_NULL, related_name="predictions"
    )
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL
    )
    kind = models.CharField(max_length=10, choices=Kind.choices)
    input_hash = models.CharField(max_length=64)
    output = models.JSONField(default=dict)
    model_version = models.CharField(max_length=30)
    latency_ms = models.PositiveIntegerField(default=0)
    accepted = models.BooleanField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self) -> str:
        return f"{self.kind} {self.model_version}"
