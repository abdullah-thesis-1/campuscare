from django.contrib import admin

from .models import (
    AIPrediction,
    Complaint,
    ComplaintAttachment,
    ComplaintComment,
    ComplaintFeedback,
    ComplaintStatusHistory,
)


class HistoryInline(admin.TabularInline):
    model = ComplaintStatusHistory
    extra = 0
    can_delete = False
    readonly_fields = ("from_status", "to_status", "actor", "note", "created_at")

    def has_add_permission(self, request, obj=None):  # type: ignore[no-untyped-def]
        return False


class CommentInline(admin.TabularInline):
    model = ComplaintComment
    extra = 0
    fields = ("author", "body", "is_internal", "created_at")
    readonly_fields = ("created_at",)


@admin.register(Complaint)
class ComplaintAdmin(admin.ModelAdmin):
    list_display = (
        "reference_no",
        "title",
        "status",
        "priority",
        "department",
        "assignee",
        "sla_breached",
        "created_at",
    )
    list_filter = ("status", "priority", "department", "sla_breached", "is_confidential")
    search_fields = ("reference_no", "title", "student__email")
    readonly_fields = ("reference_no", "created_at", "updated_at")
    raw_id_fields = ("student", "assignee")
    inlines = [HistoryInline, CommentInline]


admin.site.register(ComplaintAttachment)
admin.site.register(ComplaintFeedback)


@admin.register(AIPrediction)
class AIPredictionAdmin(admin.ModelAdmin):
    list_display = ("kind", "model_version", "accepted", "latency_ms", "created_at")
    list_filter = ("kind", "accepted", "model_version")
