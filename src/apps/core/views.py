"""Landing, role home redirect, health check and error pages."""

from django.contrib.auth.decorators import login_required
from django.db import connection
from django.http import HttpRequest, HttpResponse, JsonResponse
from django.shortcuts import redirect, render
from django.views.decorators.http import require_GET


def landing(request: HttpRequest) -> HttpResponse:
    if request.user.is_authenticated:
        return redirect("core:home")
    return render(request, "core/landing.html")


@login_required
def home(request: HttpRequest) -> HttpResponse:
    """Role-specific dashboard. Staff land on their complaint queue."""
    from apps.complaints.dashboard import dashboard_context

    if request.user.role == "STAFF":
        return redirect("complaints:queue")
    templates = {
        "STUDENT": "core/dashboard_student.html",
        "STAFF": "core/dashboard_staff.html",
        "DEPT_HEAD": "core/dashboard_staff.html",
        "ADMIN": "core/dashboard_admin.html",
    }
    return render(
        request,
        templates.get(request.user.role, "core/dashboard_student.html"),
        dashboard_context(request.user),
    )


@require_GET
def health(request: HttpRequest) -> JsonResponse:
    """Liveness/readiness: checks the database (Redis/Celery checks added in Sprint 3)."""
    checks = {"database": "ok"}
    try:
        with connection.cursor() as cur:
            cur.execute("SELECT 1")
    except Exception:
        checks["database"] = "error"
    healthy = all(v == "ok" for v in checks.values())
    return JsonResponse(
        {"status": "ok" if healthy else "error", "checks": checks}, status=200 if healthy else 503
    )


def error_403(request: HttpRequest, exception: Exception | None = None) -> HttpResponse:
    return render(request, "errors/403.html", status=403)


def error_404(request: HttpRequest, exception: Exception | None = None) -> HttpResponse:
    return render(request, "errors/404.html", status=404)


def error_500(request: HttpRequest) -> HttpResponse:
    return render(
        request, "errors/500.html", {"request_id": getattr(request, "request_id", "")}, status=500
    )
