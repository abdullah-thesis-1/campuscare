"""Sidebar navigation per role, matching the approved UI design."""

from typing import Any

from django.http import HttpRequest
from django.urls import NoReverseMatch, reverse

NAV: dict[str, list[tuple[str, str, str]]] = {
    # (label, url-or-route-name, icon)
    "STUDENT": [
        ("Dashboard", "core:home", "grid"),
        ("My complaints", "complaints:mine", "chat"),
        ("New complaint", "complaints:new", "plus"),
        ("Appointments", "#", "cal"),
        ("Notifications", "notifications:list", "bell"),
        ("Profile", "accounts:profile", "user"),
    ],
    "STAFF": [
        ("My queue", "complaints:queue", "inbox"),
        ("Schedule", "#", "cal"),
        ("Availability", "#", "clock"),
        ("Notifications", "notifications:list", "bell"),
        ("Profile", "accounts:profile", "user"),
    ],
    "DEPT_HEAD": [
        ("Department dashboard", "core:home", "chart"),
        ("Complaints", "complaints:queue", "inbox"),
        ("Notifications", "notifications:list", "bell"),
        ("Profile", "accounts:profile", "user"),
    ],
    "ADMIN": [
        ("Analytics", "core:home", "chart"),
        ("Complaints", "complaints:queue", "inbox"),
        ("Users", "admin:accounts_user_changelist", "users"),
        ("Departments", "admin:administration_department_changelist", "grid"),
        ("Deadlines & holidays", "admin:administration_slarule_changelist", "clock"),
        ("Audit log", "admin:administration_auditlog_changelist", "log"),
        ("Notifications", "notifications:list", "bell"),
    ],
}


def _href(route: str) -> str:
    if route == "#":
        return "#"
    try:
        return reverse(route)
    except NoReverseMatch:
        return "#"


def navigation(request: HttpRequest) -> dict[str, Any]:
    user = getattr(request, "user", None)
    if not user or not user.is_authenticated:
        return {}
    from apps.notifications.selectors import unread_count

    items = []
    for label, route, icon in NAV.get(user.role, []):
        href = _href(route)
        items.append(
            {
                "label": label,
                "href": href,
                "icon": icon,
                "active": href != "#" and request.path == href,
                "soon": href == "#",
            }
        )
    return {"nav_items": items, "unread_notifications": unread_count(user)}
