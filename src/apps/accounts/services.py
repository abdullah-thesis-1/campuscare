"""Account business rules (constitution Art. 7.1). Views and API call these; no rules live in views."""

import secrets
from datetime import timedelta
from typing import Any

from django.conf import settings
from django.contrib.auth import password_validation
from django.db import transaction
from django.http import HttpRequest
from django.urls import reverse
from django.utils import timezone

from apps.administration.models import AuditLog
from apps.administration.services import audit
from apps.notifications.services import notify, send_email

from .exceptions import (
    AccountInactive,
    AccountLocked,
    EmailNotVerified,
    InvalidCredentials,
    ResendLimitReached,
    TokenExpired,
    TokenInvalid,
)
from .models import AccountToken, PasswordHistory, Role, User

Purpose = AccountToken.Purpose


# ---------- tokens ----------
def _issue_token(user: User, purpose: str) -> str:
    """Create a single-use token, invalidating earlier unused ones of the same purpose."""
    minutes = (
        settings.EMAIL_VERIFY_HOURS * 60
        if purpose == Purpose.VERIFY_EMAIL
        else settings.PASSWORD_RESET_MINUTES
    )
    AccountToken.objects.filter(user=user, purpose=purpose, used_at__isnull=True).update(
        used_at=timezone.now()
    )
    raw = secrets.token_urlsafe(32)
    AccountToken.objects.create(
        user=user,
        purpose=purpose,
        token_hash=AccountToken.hash(raw),
        expires_at=timezone.now() + timedelta(minutes=minutes),
    )
    return raw


def _consume_token(raw: str, purpose: str) -> User:
    token = (
        AccountToken.objects.select_related("user")
        .filter(token_hash=AccountToken.hash(raw or ""), purpose=purpose)
        .first()
    )
    if token is None or token.used_at is not None:
        raise TokenInvalid()
    if token.is_expired:
        raise TokenExpired()
    token.used_at = timezone.now()
    token.save(update_fields=["used_at"])
    return token.user


def peek_token(raw: str, purpose: str) -> AccountToken:
    """Validate a token without using it (to show the reset form)."""
    token = (
        AccountToken.objects.select_related("user")
        .filter(token_hash=AccountToken.hash(raw or ""), purpose=purpose)
        .first()
    )
    if token is None or token.used_at is not None:
        raise TokenInvalid()
    if token.is_expired:
        raise TokenExpired()
    return token


# ---------- registration & verification ----------
@transaction.atomic
def register_student(
    *,
    full_name: str,
    email: str,
    student_id: str,
    password: str,
    department: Any = None,
    phone: str = "",
) -> User:
    user = User(
        full_name=full_name.strip(),
        email=email.strip().lower(),
        student_id=student_id.strip().upper(),
        phone=phone.strip(),
        department=department,
        role=Role.STUDENT,
    )
    password_validation.validate_password(password, user)
    user.set_password(password)
    user.save()
    send_verification_email(user)
    return user


def send_verification_email(user: User) -> None:
    raw = _issue_token(user, Purpose.VERIFY_EMAIL)
    link = settings.SITE_URL + reverse("accounts:verify", args=[raw])
    send_email(
        user.email,
        "Confirm your CampusCare account",
        f"Hi {user.full_name},\n\nConfirm your email to activate your account:\n{link}\n\n"
        f"This link works once and expires in {settings.EMAIL_VERIFY_HOURS} hours.",
    )


def resend_verification(email: str) -> None:
    """Resend silently if the account exists and is unverified (3 per hour)."""
    user = User.objects.filter(email__iexact=email.strip()).first()
    if user is None or user.is_verified:
        return
    hour_ago = timezone.now() - timedelta(hours=1)
    recent = AccountToken.objects.filter(
        user=user, purpose=Purpose.VERIFY_EMAIL, created_at__gte=hour_ago
    ).count()
    if recent >= settings.VERIFY_RESEND_PER_HOUR:
        raise ResendLimitReached()
    send_verification_email(user)


def verify_email(raw: str) -> User:
    user = _consume_token(raw, Purpose.VERIFY_EMAIL)
    if not user.is_verified:
        user.email_verified_at = timezone.now()
        user.save(update_fields=["email_verified_at"])
        notify(user, "Email verified", "Your account is ready. You can now log in.")
    return user


# ---------- login & lockout ----------
def authenticate_user(email: str, password: str, request: HttpRequest | None = None) -> User:
    """Check credentials with lockout after N consecutive failures. Raises a DomainError on failure."""
    email = (email or "").strip().lower()
    user = User.objects.filter(email__iexact=email).first()
    if user is None:
        User().set_password(password)  # equalize timing
        audit(AuditLog.Event.LOGIN_FAILED, actor_label=email, target=email, request=request)
        raise InvalidCredentials()
    if user.is_locked:
        raise AccountLocked()
    if not user.check_password(password):
        user.failed_login_count += 1
        fields = ["failed_login_count"]
        audit(AuditLog.Event.LOGIN_FAILED, actor_label=email, target=email, request=request)
        if user.failed_login_count >= settings.LOGIN_MAX_FAILURES:
            user.locked_until = timezone.now() + timedelta(minutes=settings.LOGIN_LOCK_MINUTES)
            user.failed_login_count = 0
            fields.append("locked_until")
            user.save(update_fields=fields)
            audit(
                AuditLog.Event.ACCOUNT_LOCKED,
                actor=user,
                target=email,
                request=request,
                details={"minutes": settings.LOGIN_LOCK_MINUTES},
            )
            send_email(
                user.email,
                "Your CampusCare account was locked",
                "We locked your account for 15 minutes after 5 failed login attempts. "
                "If this wasn't you, reset your password.",
            )
            raise AccountLocked()
        user.save(update_fields=fields)
        remaining = settings.LOGIN_MAX_FAILURES - user.failed_login_count
        raise InvalidCredentials(details={"attempts_left": remaining})
    if not user.is_active:
        raise AccountInactive()
    if not user.is_verified:
        raise EmailNotVerified()
    if user.failed_login_count or user.locked_until:
        user.failed_login_count = 0
        user.locked_until = None
        user.save(update_fields=["failed_login_count", "locked_until"])
    audit(AuditLog.Event.LOGIN, actor=user, request=request)
    return user


def unlock_user(user: User, by: User, request: HttpRequest | None = None) -> None:
    user.locked_until = None
    user.failed_login_count = 0
    user.save(update_fields=["locked_until", "failed_login_count"])
    audit(
        AuditLog.Event.SETTINGS_CHANGED,
        actor=by,
        target=user.email,
        details={"action": "unlock"},
        request=request,
    )


# ---------- passwords ----------
def _store_history(user: User) -> None:
    if user.password:
        PasswordHistory.objects.create(user=user, password=user.password)


@transaction.atomic
def set_new_password(user: User, new_password: str) -> None:
    password_validation.validate_password(new_password, user)
    _store_history(user)
    user.set_password(new_password)
    user.save(update_fields=["password"])


def change_password(user: User, current: str, new: str, request: HttpRequest | None = None) -> None:
    if not user.check_password(current):
        raise InvalidCredentials("Your current password is incorrect.")
    set_new_password(user, new)
    audit(AuditLog.Event.PASSWORD_CHANGED, actor=user, request=request)
    send_email(
        user.email,
        "Your CampusCare password was changed",
        "Your password was just changed. If this wasn't you, contact the IT Help Desk immediately.",
    )


def request_password_reset(email: str) -> None:
    """Always behaves the same whether or not the email exists (no account enumeration)."""
    user = User.objects.filter(email__iexact=(email or "").strip(), is_active=True).first()
    if user is None:
        return
    raw = _issue_token(user, Purpose.RESET_PASSWORD)
    link = settings.SITE_URL + reverse("accounts:reset", args=[raw])
    send_email(
        user.email,
        "Reset your CampusCare password",
        f"Use this link to set a new password:\n{link}\n\n"
        f"It works once and expires in {settings.PASSWORD_RESET_MINUTES} minutes.",
    )


def reset_password(raw: str, new_password: str, request: HttpRequest | None = None) -> User:
    token = peek_token(raw, Purpose.RESET_PASSWORD)
    set_new_password(
        token.user, new_password
    )  # validate first so a bad password doesn't burn the link
    user = _consume_token(raw, Purpose.RESET_PASSWORD)
    user.locked_until = None
    user.failed_login_count = 0
    user.save(update_fields=["locked_until", "failed_login_count"])
    audit(AuditLog.Event.PASSWORD_RESET, actor=user, request=request)
    return user


# ---------- profile & data ----------
def update_profile(user: User, *, full_name: str, phone: str) -> User:
    user.full_name = full_name.strip()
    user.phone = phone.strip()
    user.save(update_fields=["full_name", "phone", "updated_at"])
    return user


def export_user_data(user: User) -> dict[str, Any]:
    """Everything we store about the user, as JSON-safe data (Art. 7.4)."""
    return {
        "profile": {
            "full_name": user.full_name,
            "email": user.email,
            "role": user.role,
            "student_id": user.student_id,
            "staff_id": user.staff_id,
            "phone": user.phone,
            "department": user.department.name if user.department else None,
            "date_joined": user.date_joined.isoformat(),
        },
        "notifications": list(user.notifications.values("title", "body", "created_at", "read_at")),
        "exported_at": timezone.now().isoformat(),
    }


def deactivate_account(
    user: User, by: User | None = None, request: HttpRequest | None = None
) -> None:
    user.is_active = False
    user.deactivated_at = timezone.now()
    user.save(update_fields=["is_active", "deactivated_at"])
    audit(AuditLog.Event.USER_DEACTIVATED, actor=by or user, target=user.email, request=request)
