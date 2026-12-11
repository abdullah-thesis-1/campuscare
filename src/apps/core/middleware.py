"""Request ID and security header middleware."""

import logging
import threading
import uuid
from collections.abc import Callable

from django.conf import settings
from django.http import HttpRequest, HttpResponse

_local = threading.local()


def get_request_id() -> str:
    """Return the current request id, or '-' outside a request."""
    return getattr(_local, "request_id", "-")


class RequestIdMiddleware:
    """Attach a short request id to every request, log line and response."""

    def __init__(self, get_response: Callable[[HttpRequest], HttpResponse]) -> None:
        self.get_response = get_response

    def __call__(self, request: HttpRequest) -> HttpResponse:
        rid = request.headers.get("X-Request-ID") or f"req_{uuid.uuid4().hex[:8]}"
        _local.request_id = rid
        request.request_id = rid  # type: ignore[attr-defined]
        response = self.get_response(request)
        response["X-Request-ID"] = rid
        _local.request_id = "-"
        return response


class RequestIdLogFilter(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        record.request_id = get_request_id()
        return True


class SecurityHeadersMiddleware:
    """Adds Content-Security-Policy (Art. 7.2, A05)."""

    def __init__(self, get_response: Callable[[HttpRequest], HttpResponse]) -> None:
        self.get_response = get_response

    def __call__(self, request: HttpRequest) -> HttpResponse:
        response = self.get_response(request)
        if not request.path.startswith(("/api/docs", "/api/redoc", "/django-admin")):
            response.setdefault("Content-Security-Policy", settings.CONTENT_SECURITY_POLICY)
        return response
