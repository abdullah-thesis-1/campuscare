"""Celery app. Windows: run the worker with --pool=solo."""

import os

from celery import Celery

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "campuscare.settings.dev")

app = Celery("campuscare")
app.config_from_object("django.conf:settings", namespace="CELERY")
app.autodiscover_tasks()
