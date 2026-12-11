from celery import shared_task
from django.core.mail import send_mail

from .models import EmailLog


@shared_task(bind=True, max_retries=3)
def send_email_task(self, log_id: str, to: str, subject: str, body: str) -> None:  # type: ignore[no-untyped-def]
    """Send one email. Retries 3 times with 1, 4, 16 minute backoff (Art. 9.6)."""
    log = EmailLog.objects.get(pk=log_id)
    log.attempts += 1
    try:
        send_mail(subject, body, None, [to])
    except Exception as exc:
        log.status = EmailLog.Status.FAILED
        log.error = str(exc)[:300]
        log.save(update_fields=["attempts", "status", "error", "updated_at"])
        raise self.retry(exc=exc, countdown=60 * (4**self.request.retries)) from exc
    log.status = EmailLog.Status.SENT
    log.save(update_fields=["attempts", "status", "updated_at"])
