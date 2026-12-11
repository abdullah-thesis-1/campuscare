from django.contrib import admin

from .models import AuditLog, Category, Department, Holiday, ServiceOffice, SLARule


@admin.register(Department)
class DepartmentAdmin(admin.ModelAdmin):
    list_display = ("name", "code", "head", "handles_complaints", "is_active")
    search_fields = ("name", "code")


@admin.register(Category)
class CategoryAdmin(admin.ModelAdmin):
    list_display = (
        "name",
        "default_department",
        "always_confidential",
        "allow_anonymous",
        "is_active",
    )


@admin.register(ServiceOffice)
class ServiceOfficeAdmin(admin.ModelAdmin):
    list_display = ("name", "department", "default_slot_minutes", "location", "is_active")


@admin.register(SLARule)
class SLARuleAdmin(admin.ModelAdmin):
    list_display = (
        "priority",
        "first_response_hours",
        "resolution_hours",
        "business_hours_only",
        "warn_at_percent",
    )


@admin.register(Holiday)
class HolidayAdmin(admin.ModelAdmin):
    list_display = ("date", "name")


@admin.register(AuditLog)
class AuditLogAdmin(admin.ModelAdmin):
    list_display = ("created_at", "actor_label", "event", "target", "ip_address")
    list_filter = ("event",)
    search_fields = ("actor_label", "target")
    readonly_fields = [f.name for f in AuditLog._meta.fields]

    def has_add_permission(self, request):  # type: ignore[no-untyped-def]
        return False

    def has_change_permission(self, request, obj=None):  # type: ignore[no-untyped-def]
        return False

    def has_delete_permission(self, request, obj=None):  # type: ignore[no-untyped-def]
        return False
