"""Domain errors and the single API error format (constitution Art. 8.1 rule 4)."""

from typing import Any

from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import exception_handler

from .middleware import get_request_id


class DomainError(Exception):
    """Base class for business-rule errors raised by services."""

    code = "DOMAIN_ERROR"
    http_status = status.HTTP_422_UNPROCESSABLE_ENTITY
    message = "This action is not allowed."

    def __init__(self, message: str | None = None, details: dict[str, Any] | None = None) -> None:
        self.message = message or self.message
        self.details = details or {}
        super().__init__(self.message)


def error_body(code: str, message: str, details: Any = None) -> dict[str, Any]:
    return {
        "error": {
            "code": code,
            "message": message,
            "details": details or {},
            "request_id": get_request_id(),
        }
    }


_CODES = {
    400: "VALIDATION_ERROR",
    401: "NOT_AUTHENTICATED",
    403: "PERMISSION_DENIED",
    404: "NOT_FOUND",
    405: "METHOD_NOT_ALLOWED",
    429: "RATE_LIMITED",
}


def api_exception_handler(exc: Exception, context: dict[str, Any]) -> Response | None:
    """Convert every API error to {"error": {code, message, details, request_id}}."""
    if isinstance(exc, DomainError):
        return Response(error_body(exc.code, exc.message, exc.details), status=exc.http_status)
    response = exception_handler(exc, context)
    if response is None:
        return None
    code = _CODES.get(response.status_code, "ERROR")
    data = response.data
    if isinstance(data, dict) and set(data) == {"detail"}:
        message, details = str(data["detail"]), {}
    else:
        message, details = "Please correct the highlighted fields.", data
    response.data = error_body(code, message, details)
    return response
