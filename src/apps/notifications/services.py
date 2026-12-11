"""Notification services. Email goes through Celery so requests never wait on SMTP."""

from typing import Any

from django.db import transaction
from django.utils import timezone

from .models import EmailLog, Notification


def send_email(to: str, subject: str, body: str) -> None:
    from .tasks import send_email_task

    log = EmailLog.objects.create(to=to, subject=subject)
    transaction.on_commit(lambda: send_email_task.delay(str(log.id), to, subject, body))


def notify(
    user: Any,
    title: str,
    body: str = "",
    *,
    kind: str = Notification.Kind.ACCOUNT,
    link: str = "",
    email: bool = False,
) -> Notification:
    n = Notification.objects.create(user=user, title=title, body=body, kind=kind, link=link)
    if email:
        send_email(user.email, title, body)
    return n


def mark_read(user: Any, notification_id: Any) -> None:
    Notification.objects.filter(user=user, pk=notification_id, read_at__isnull=True).update(
        read_at=timezone.now()
    )


def mark_all_read(user: Any) -> int:
    return Notification.objects.filter(user=user, read_at__isnull=True).update(
        read_at=timezone.now()
    )
