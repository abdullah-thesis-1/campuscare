from typing import Any

from django.db.models import QuerySet

from .models import Notification


def unread_count(user: Any) -> int:
    return Notification.objects.filter(user=user, read_at__isnull=True).count()


def for_user(user: Any, *, only_unread: bool = False) -> QuerySet[Notification]:
    qs = Notification.objects.filter(user=user)
    return qs.filter(read_at__isnull=True) if only_unread else qs
