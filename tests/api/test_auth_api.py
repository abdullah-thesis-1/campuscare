"""API tests for /api/v1/auth/ - status codes, error body, lockout, auth (constitution Art. 8.1, 14.3 rule 6)."""

import allure
import pytest
from django.urls import reverse

from apps.accounts.models import User

pytestmark = [
    pytest.mark.api,
    pytest.mark.auth,
    pytest.mark.django_db,
    allure.epic("Accounts"),
    allure.feature("Auth API"),
]


def assert_error(resp, status, code):
    assert resp.status_code == status, resp.content
    body = resp.json()
    assert set(body) == {"error"}
    assert body["error"]["code"] == code
    assert body["error"]["request_id"].startswith("req_")


@pytest.mark.tc("TC-AUTH-070")
@pytest.mark.smoke
@pytest.mark.p1
def test_register_201(api_client, academic_dept):
    resp = api_client.post(
        reverse("api-register"),
        {
            "full_name": "Ayesha Khan",
            "email": "ayesha.khan@campus.edu.pk",
            "student_id": "22BSCS-0456",
            "department": str(academic_dept.pk),
            "password": "Sprint#Ready26",
        },
        format="json",
    )
    assert resp.status_code == 201, resp.content
    assert resp.json()["role"] == "STUDENT"
    assert "password" not in resp.json()


@pytest.mark.tc("TC-AUTH-071")
def test_register_duplicate_email_400(api_client, student):
    resp = api_client.post(
        reverse("api-register"),
        {
            "full_name": "Other Person",
            "email": "STUDENT1@campus.edu.pk",
            "student_id": "22BSCS-0999",
            "department": str(student.department.pk),
            "password": "Sprint#Ready26",
        },
        format="json",
    )
    assert_error(resp, 400, "VALIDATION_ERROR")
    assert "email" in resp.json()["error"]["details"]


@pytest.mark.tc("TC-AUTH-072")
@pytest.mark.parametrize("field", ["full_name", "email", "student_id", "department", "password"])
def test_register_missing_required_field_400(api_client, academic_dept, field):
    data = {
        "full_name": "Ayesha Khan",
        "email": "x@campus.edu.pk",
        "student_id": "22BSCS-0456",
        "department": str(academic_dept.pk),
        "password": "Sprint#Ready26",
    }
    data.pop(field)
    resp = api_client.post(reverse("api-register"), data, format="json")
    assert_error(resp, 400, "VALIDATION_ERROR")
    assert field in resp.json()["error"]["details"]


@pytest.mark.tc("TC-AUTH-073")
@pytest.mark.smoke
@pytest.mark.p1
def test_login_returns_tokens(api_client, student, password):
    resp = api_client.post(
        reverse("api-login"), {"email": student.email, "password": password}, format="json"
    )
    assert resp.status_code == 200
    assert {"access", "refresh", "user"} <= set(resp.json())


@pytest.mark.tc("TC-AUTH-074")
def test_login_wrong_password_401_counts_attempt(api_client, student):
    resp = api_client.post(
        reverse("api-login"), {"email": student.email, "password": "Wrong#1234"}, format="json"
    )
    assert_error(resp, 401, "INVALID_CREDENTIALS")
    assert resp.json()["error"]["details"]["attempts_left"] == 4
    student.refresh_from_db()
    assert student.failed_login_count == 1  # not rolled back


@pytest.mark.tc("TC-AUTH-075")
@pytest.mark.security
def test_login_locks_after_five_failures_423(api_client, student, password):
    for _ in range(4):
        api_client.post(
            reverse("api-login"), {"email": student.email, "password": "Wrong#1234"}, format="json"
        )
    resp = api_client.post(
        reverse("api-login"), {"email": student.email, "password": "Wrong#1234"}, format="json"
    )
    assert_error(resp, 423, "ACCOUNT_LOCKED")
    resp = api_client.post(
        reverse("api-login"), {"email": student.email, "password": password}, format="json"
    )
    assert_error(resp, 423, "ACCOUNT_LOCKED")


@pytest.mark.tc("TC-AUTH-076")
def test_login_unverified_403(api_client, unverified_student, password):
    resp = api_client.post(
        reverse("api-login"),
        {"email": unverified_student.email, "password": password},
        format="json",
    )
    assert_error(resp, 403, "EMAIL_NOT_VERIFIED")


@pytest.mark.tc("TC-AUTH-077")
@pytest.mark.security
def test_me_requires_auth_401(api_client):
    assert_error(api_client.get(reverse("api-me")), 401, "NOT_AUTHENTICATED")


@pytest.mark.tc("TC-AUTH-078")
def test_me_returns_profile_with_bearer_token(api_client, student, password):
    tokens = api_client.post(
        reverse("api-login"), {"email": student.email, "password": password}, format="json"
    ).json()
    api_client.credentials(HTTP_AUTHORIZATION=f"Bearer {tokens['access']}")
    resp = api_client.get(reverse("api-me"))
    assert resp.status_code == 200
    assert resp.json()["email"] == student.email


@pytest.mark.tc("TC-AUTH-079")
@pytest.mark.security
def test_me_cannot_change_role(auth_api, student):
    resp = auth_api.patch(
        reverse("api-me"), {"role": "ADMIN", "full_name": "Ayesha K"}, format="json"
    )
    assert resp.status_code == 200
    assert User.objects.get(pk=student.pk).role == "STUDENT"


@pytest.mark.tc("TC-AUTH-080")
def test_logout_blacklists_refresh(api_client, student, password):
    tokens = api_client.post(
        reverse("api-login"), {"email": student.email, "password": password}, format="json"
    ).json()
    api_client.credentials(HTTP_AUTHORIZATION=f"Bearer {tokens['access']}")
    assert (
        api_client.post(
            reverse("api-logout"), {"refresh": tokens["refresh"]}, format="json"
        ).status_code
        == 204
    )
    resp = api_client.post(reverse("api-refresh"), {"refresh": tokens["refresh"]}, format="json")
    assert resp.status_code == 401


@pytest.mark.tc("TC-AUTH-081")
@pytest.mark.security
def test_forgot_password_same_response_for_unknown_email(api_client, student):
    a = api_client.post(reverse("api-password-forgot"), {"email": student.email}, format="json")
    b = api_client.post(
        reverse("api-password-forgot"), {"email": "ghost@campus.edu.pk"}, format="json"
    )
    assert a.status_code == b.status_code == 200
    assert a.json() == b.json()


@pytest.mark.tc("TC-CORE-001")
@pytest.mark.smoke
def test_health_ok(client, db):
    resp = client.get(reverse("core:health"))
    assert resp.status_code == 200
    assert resp.json()["status"] == "ok"
    assert resp["X-Request-ID"].startswith("req_")


@pytest.mark.tc("TC-SEC-001")
@pytest.mark.security
def test_security_headers_present(client, db):
    resp = client.get(reverse("accounts:login"))
    assert resp["X-Frame-Options"] == "DENY"
    assert resp["X-Content-Type-Options"] == "nosniff"
    assert "default-src 'self'" in resp["Content-Security-Policy"]
