"""Service-level tests: registration, verification, lockout, reset, history (constitution Art. 7.1)."""

from datetime import timedelta

import allure
import pytest
import time_machine
from django.core import mail
from django.core.exceptions import ValidationError
from django.utils import timezone

from apps.accounts import services
from apps.accounts.exceptions import (
    AccountLocked,
    EmailNotVerified,
    InvalidCredentials,
    ResendLimitReached,
    TokenExpired,
    TokenInvalid,
)
from apps.accounts.models import AccountToken, User
from apps.administration.models import AuditLog

pytestmark = [pytest.mark.unit, pytest.mark.auth, pytest.mark.django_db, allure.epic("Accounts")]


def _token_from_mail() -> str:
    return mail.outbox[-1].body.split("/")[-2]


@allure.feature("Registration")
@pytest.mark.tc("TC-AUTH-030")
@pytest.mark.p1
def test_register_creates_unverified_student_and_sends_email(
    academic_dept, django_capture_on_commit_callbacks
):
    with django_capture_on_commit_callbacks(execute=True):
        user = services.register_student(
            full_name="Ayesha Khan",
            email="Ayesha.Khan@campus.edu.pk",
            student_id="22bscs-0456",
            password="Sprint#Ready26",
            department=academic_dept,
        )
    assert user.email == "ayesha.khan@campus.edu.pk"
    assert user.student_id == "22BSCS-0456"
    assert not user.is_verified
    assert len(mail.outbox) == 1
    assert "Confirm your CampusCare account" in mail.outbox[0].subject


@allure.feature("Registration")
@pytest.mark.tc("TC-AUTH-031")
def test_register_rejects_weak_password(academic_dept):
    with pytest.raises(ValidationError):
        services.register_student(
            full_name="Ayesha Khan",
            email="a@campus.edu.pk",
            student_id="22BSCS-0001",
            password="password",
            department=academic_dept,
        )


@allure.feature("Email verification")
@pytest.mark.tc("TC-AUTH-032")
def test_verify_link_is_single_use(unverified_student, django_capture_on_commit_callbacks):
    with django_capture_on_commit_callbacks(execute=True):
        services.send_verification_email(unverified_student)
    raw = _token_from_mail()
    services.verify_email(raw)
    unverified_student.refresh_from_db()
    assert unverified_student.is_verified
    with pytest.raises(TokenInvalid):
        services.verify_email(raw)


@allure.feature("Email verification")
@pytest.mark.tc("TC-AUTH-033")
@pytest.mark.timebased
def test_verify_link_expires_after_24_hours(unverified_student, django_capture_on_commit_callbacks):
    with django_capture_on_commit_callbacks(execute=True):
        services.send_verification_email(unverified_student)
    raw = _token_from_mail()
    with (
        time_machine.travel(timezone.now() + timedelta(hours=24, seconds=1)),
        pytest.raises(TokenExpired),
    ):
        services.verify_email(raw)


@allure.feature("Email verification")
@pytest.mark.tc("TC-AUTH-034")
def test_resend_limit_three_per_hour(unverified_student):
    for _ in range(3):
        services.resend_verification(unverified_student.email)
    with pytest.raises(ResendLimitReached):
        services.resend_verification(unverified_student.email)


@allure.feature("Login")
@pytest.mark.tc("TC-AUTH-040")
@pytest.mark.p1
@pytest.mark.smoke
def test_login_success_resets_counter(student, password):
    student.failed_login_count = 3
    student.save()
    user = services.authenticate_user("STUDENT1@campus.edu.pk", password)
    assert user == student
    student.refresh_from_db()
    assert student.failed_login_count == 0
    assert AuditLog.objects.filter(event="LOGIN", actor=student).exists()


@allure.feature("Login")
@pytest.mark.tc("TC-AUTH-041")
def test_login_unknown_email_gives_generic_error(db):
    with pytest.raises(InvalidCredentials) as exc:
        services.authenticate_user("nobody@campus.edu.pk", "Sprint#Ready26")
    assert exc.value.message == "Email or password is incorrect."


@allure.feature("Login lockout")
@pytest.mark.tc("TC-AUTH-042")
@pytest.mark.p1
def test_fourth_failure_not_locked_fifth_failure_locks(student):
    for _ in range(4):
        with pytest.raises(InvalidCredentials):
            services.authenticate_user(student.email, "Wrong#1234")
    student.refresh_from_db()
    assert not student.is_locked  # boundary: 4 failures
    with pytest.raises(AccountLocked):
        services.authenticate_user(student.email, "Wrong#1234")
    student.refresh_from_db()
    assert student.is_locked  # boundary: 5th failure locks
    assert AuditLog.objects.filter(event="ACCOUNT_LOCKED").count() == 1


@allure.feature("Login lockout")
@pytest.mark.tc("TC-AUTH-043")
@pytest.mark.timebased
def test_locked_account_rejects_correct_password_until_15_minutes_pass(student, password):
    student.locked_until = timezone.now() + timedelta(minutes=15)
    student.save()
    with pytest.raises(AccountLocked):
        services.authenticate_user(student.email, password)
    with time_machine.travel(timezone.now() + timedelta(minutes=15, seconds=1)):
        assert services.authenticate_user(student.email, password) == student


@allure.feature("Login")
@pytest.mark.tc("TC-AUTH-044")
def test_unverified_user_cannot_log_in(unverified_student, password):
    with pytest.raises(EmailNotVerified):
        services.authenticate_user(unverified_student.email, password)


@allure.feature("Password reset")
@pytest.mark.tc("TC-AUTH-050")
def test_reset_for_unknown_email_sends_nothing(db, django_capture_on_commit_callbacks):
    with django_capture_on_commit_callbacks(execute=True):
        services.request_password_reset("ghost@campus.edu.pk")
    assert mail.outbox == []


@allure.feature("Password reset")
@pytest.mark.tc("TC-AUTH-051")
@pytest.mark.p1
def test_reset_changes_password_and_unlocks(student, django_capture_on_commit_callbacks):
    student.locked_until = timezone.now() + timedelta(minutes=10)
    student.save()
    with django_capture_on_commit_callbacks(execute=True):
        services.request_password_reset(student.email)
    raw = _token_from_mail()
    services.reset_password(raw, "Fresh#Start2027")
    student.refresh_from_db()
    assert student.check_password("Fresh#Start2027")
    assert not student.is_locked
    with pytest.raises(TokenInvalid):
        services.reset_password(raw, "Another#Pass2028")


@allure.feature("Password reset")
@pytest.mark.tc("TC-AUTH-052")
@pytest.mark.timebased
def test_reset_link_expires_after_30_minutes(student, django_capture_on_commit_callbacks):
    with django_capture_on_commit_callbacks(execute=True):
        services.request_password_reset(student.email)
    raw = _token_from_mail()
    with (
        time_machine.travel(timezone.now() + timedelta(minutes=30, seconds=1)),
        pytest.raises(TokenExpired),
    ):
        services.reset_password(raw, "Fresh#Start2027")


@allure.feature("Password history")
@pytest.mark.tc("TC-AUTH-053")
def test_cannot_reuse_last_three_passwords(student, password):
    services.change_password(student, password, "Second#Pass1")
    services.change_password(student, "Second#Pass1", "Third#Pass22")
    for reused in (password, "Second#Pass1", "Third#Pass22"):
        with pytest.raises(ValidationError):
            services.set_new_password(student, reused)
    services.change_password(student, "Third#Pass22", "Fourth#Pass3")
    services.change_password(student, "Fourth#Pass3", "Fifth#Pass44")
    services.set_new_password(student, password)  # 4 changes ago: allowed again


@allure.feature("Password change")
@pytest.mark.tc("TC-AUTH-054")
def test_change_password_requires_current(student):
    with pytest.raises(InvalidCredentials):
        services.change_password(student, "Wrong#1234", "New#Pass2027")


@allure.feature("Tokens")
@pytest.mark.tc("TC-AUTH-055")
@pytest.mark.security
def test_tokens_are_stored_hashed(unverified_student, django_capture_on_commit_callbacks):
    with django_capture_on_commit_callbacks(execute=True):
        services.send_verification_email(unverified_student)
    raw = _token_from_mail()
    assert not AccountToken.objects.filter(token_hash=raw).exists()
    assert AccountToken.objects.filter(token_hash=AccountToken.hash(raw)).exists()


@allure.feature("Data export")
@pytest.mark.tc("TC-AUTH-060")
def test_export_contains_profile_and_no_password(student):
    data = services.export_user_data(student)
    assert data["profile"]["email"] == student.email
    assert "password" not in str(data).lower()


@allure.feature("Deactivation")
@pytest.mark.tc("TC-AUTH-061")
def test_deactivated_user_cannot_log_in(student, password):
    services.deactivate_account(student)
    from apps.accounts.exceptions import AccountInactive

    with pytest.raises(AccountInactive):
        services.authenticate_user(student.email, password)
    assert User.objects.get(pk=student.pk).deactivated_at is not None
