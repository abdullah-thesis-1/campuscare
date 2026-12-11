"""Numbers for the role dashboards (full analytics arrive in Sprint 4)."""

from typing import Any

from django.db.models import Avg

from .models import OPEN_STATUSES, ComplaintFeedback, Status
from .policies import visible_complaints


def dashboard_context(user: Any) -> dict[str, Any]:
    qs = visible_complaints(user)
    open_qs = qs.filter(status__in=OPEN_STATUSES)
    return {
        "kpi_open": open_qs.count(),
        "kpi_unassigned": qs.filter(status=Status.SUBMITTED).count(),
        "kpi_resolved": qs.filter(status__in=[Status.RESOLVED, Status.CLOSED]).count(),
        "kpi_breached": open_qs.filter(sla_breached=True).count(),
        "kpi_rating": ComplaintFeedback.objects.filter(complaint__in=qs).aggregate(r=Avg("rating"))[
            "r"
        ],
        "recent_complaints": qs.order_by("-created_at")[:5],
    }
