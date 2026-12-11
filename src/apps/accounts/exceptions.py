from rest_framework import status

from apps.core.exceptions import DomainError


class InvalidCredentials(DomainError):
    code = "INVALID_CREDENTIALS"
    http_status = status.HTTP_401_UNAUTHORIZED
    message = "Email or password is incorrect."


class AccountLocked(DomainError):
    code = "ACCOUNT_LOCKED"
    http_status = status.HTTP_423_LOCKED
    message = "Too many failed attempts. Your account is locked for 15 minutes."


class EmailNotVerified(DomainError):
    code = "EMAIL_NOT_VERIFIED"
    http_status = status.HTTP_403_FORBIDDEN
    message = "Please confirm your email first. We can send you a new link."


class AccountInactive(DomainError):
    code = "ACCOUNT_INACTIVE"
    http_status = status.HTTP_403_FORBIDDEN
    message = "This account is deactivated. Contact the administrator."


class TokenInvalid(DomainError):
    code = "TOKEN_INVALID"
    http_status = status.HTTP_400_BAD_REQUEST
    message = "This link is invalid or has already been used."


class TokenExpired(DomainError):
    code = "TOKEN_EXPIRED"
    http_status = status.HTTP_400_BAD_REQUEST
    message = "This link has expired. Request a new one."


class ResendLimitReached(DomainError):
    code = "RESEND_LIMIT"
    http_status = status.HTTP_429_TOO_MANY_REQUESTS
    message = "You can request at most 3 links per hour. Please try again later."
