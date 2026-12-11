"""Field and password validators (constitution Art. 9.1 and Art. 7.1)."""

import re
from typing import Any

from django.conf import settings
from django.contrib.auth.hashers import check_password
from django.core.exceptions import ValidationError
from django.utils.translation import gettext as _

NAME_RE = re.compile(r"^[A-Za-z][A-Za-z .'\-]{1,48}[A-Za-z.]$")
STUDENT_ID_RE = re.compile(r"^[0-9]{2}[A-Z]{2,4}-[0-9]{3,4}$")
STAFF_ID_RE = re.compile(r"^STF-[0-9]{4}$")
PHONE_RE = re.compile(r"^03[0-9]{9}$")


def validate_full_name(value: str) -> None:
    value = value.strip()
    if not 3 <= len(value) <= 50 or not NAME_RE.match(value):
        raise ValidationError(
            _("Enter 3–50 letters. Only spaces, dots, hyphens and apostrophes are allowed."),
            code="invalid_name",
        )


def validate_campus_email(value: str) -> None:
    domain = settings.CAMPUS_EMAIL_DOMAIN.lower()
    if len(value) > 100 or not value.lower().endswith("@" + domain):
        raise ValidationError(
            _("Use your university email ending with @%(d)s.") % {"d": domain},
            code="invalid_domain",
        )


def validate_student_id(value: str) -> None:
    if not STUDENT_ID_RE.match(value):
        raise ValidationError(
            _("Student ID must look like 22BSCS-0456."), code="invalid_student_id"
        )


def validate_staff_id(value: str) -> None:
    if not STAFF_ID_RE.match(value):
        raise ValidationError(_("Staff ID must look like STF-0142."), code="invalid_staff_id")


def validate_phone(value: str) -> None:
    if value and not PHONE_RE.match(value):
        raise ValidationError(
            _("Phone must be 11 digits starting with 03, e.g. 03001234567."), code="invalid_phone"
        )


class MaximumLengthValidator:
    def __init__(self, max_length: int = 64) -> None:
        self.max_length = max_length

    def validate(self, password: str, user: Any = None) -> None:
        if len(password) > self.max_length:
            raise ValidationError(
                _("Password must be at most %(n)d characters.") % {"n": self.max_length},
                code="password_too_long",
            )

    def get_help_text(self) -> str:
        return _("At most %(n)d characters.") % {"n": self.max_length}


class ComplexityValidator:
    """At least one upper, one lower, one digit and one special character; not equal to the email."""

    def validate(self, password: str, user: Any = None) -> None:
        missing = []
        if not re.search(r"[A-Z]", password):
            missing.append(_("an uppercase letter"))
        if not re.search(r"[a-z]", password):
            missing.append(_("a lowercase letter"))
        if not re.search(r"[0-9]", password):
            missing.append(_("a number"))
        if not re.search(r"[^A-Za-z0-9]", password):
            missing.append(_("a special character"))
        if missing:
            raise ValidationError(
                _("Password needs %(m)s.") % {"m": ", ".join(missing)}, code="password_complexity"
            )
        email = getattr(user, "email", "") or ""
        if email and password.lower() in {email.lower(), email.split("@")[0].lower()}:
            raise ValidationError(_("Password can't be your email."), code="password_is_email")

    def get_help_text(self) -> str:
        return _("Use upper and lower case letters, a number and a special character.")


class PasswordHistoryValidator:
    """Reject the current password and the last N previous passwords."""

    def __init__(self, history: int = 3) -> None:
        self.history = history

    def validate(self, password: str, user: Any = None) -> None:
        if user is None or getattr(getattr(user, "_state", None), "adding", True):
            return  # new, unsaved user: no history yet
        hashes = [user.password] if user.password else []
        hashes += list(user.password_history.values_list("password", flat=True)[: self.history])
        if any(h and check_password(password, h) for h in hashes):
            raise ValidationError(
                _(
                    "You used this password recently. Choose one you haven't used in your last %(n)d "
                    "passwords."
                )
                % {"n": self.history},
                code="password_reused",
            )

    def get_help_text(self) -> str:
        return _("Can't be one of your last %(n)d passwords.") % {"n": self.history}
