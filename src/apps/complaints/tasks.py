"""Scheduled complaint jobs, run by Celery beat (see CELERY_BEAT_SCHEDULE in settings)."""

from celery import shared_task

from . import services


@shared_task
def sla_sweep() -> dict[str, int]:
    return services.run_sla_sweep()


@shared_task
def auto_close() -> int:
    return services.auto_close_resolved()
