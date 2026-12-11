"""Complaint business-rule errors. Each maps to one API error code (Art. 8.1)."""

from rest_framework import status

from apps.core.exceptions import DomainError


class ComplaintValidationError(DomainError):
    code = "VALIDATION_ERROR"
    http_status = status.HTTP_400_BAD_REQUEST
    message = "Please correct the highlighted fields."


class InvalidTransition(DomainError):
    code = "INVALID_TRANSITION"
    http_status = status.HTTP_409_CONFLICT
    message = "This status change is not allowed from the current status."


class TransitionNotPermitted(DomainError):
    code = "PERMISSION_DENIED"
    http_status = status.HTTP_403_FORBIDDEN
    message = "You are not allowed to make this change."


class OpenLimitReached(DomainError):
    code = "OPEN_COMPLAINT_LIMIT"
    message = "You already have 5 open complaints. Wait for one to close before adding another."


class DuplicateSuspected(DomainError):
    code = "DUPLICATE_SUSPECTED"
    http_status = status.HTTP_409_CONFLICT
    message = "This looks like a complaint you already submitted. Confirm it is a different issue."


class ReopenWindowClosed(DomainError):
    code = "REOPEN_WINDOW_CLOSED"
    message = "Complaints can only be reopened within 7 days of being resolved."


class ReopenLimitReached(DomainError):
    code = "REOPEN_LIMIT_REACHED"
    message = "This complaint has already been reopened twice. Please submit a new complaint."


class FileTooLarge(DomainError):
    code = "FILE_TOO_LARGE"
    http_status = status.HTTP_413_REQUEST_ENTITY_TOO_LARGE
    message = "Each file must be 5 MB or smaller."


class UnsupportedFileType(DomainError):
    code = "UNSUPPORTED_FILE_TYPE"
    http_status = status.HTTP_415_UNSUPPORTED_MEDIA_TYPE
    message = "Only JPG, PNG and PDF files are allowed."
