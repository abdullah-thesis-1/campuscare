"""Security tests mapped to the OWASP Top 10 (constitution Art. 7). Run in CI on every push."""

import allure
import pytest
from django.core.cache import cache
from django.test import Client
from django.urls import reverse
from rest_framework.throttling import ScopedRateThrottle

pytestmark = [
    pytest.mark.security,
    allure.epic("Non-functional"),
    allure.feature("Security (OWASP)"),
]


@allure.title("TC-SEC-001: A05 Security headers on every page")
@pytest.mark.tc("TC-SEC-001")
@pytest.mark.p1
@pytest.mark.parametrize("url_name", ["core:landing", "accounts:login", "accounts:register"])
def test_security_headers(client, db, url_name):
    resp = client.get(reverse(url_name))
    csp = resp["Content-Security-Policy"]
    assert "default-src 'self'" in csp
    assert "frame-ancestors 'none'" in csp
    assert "'unsafe-eval'" not in csp
    assert resp["X-Frame-Options"] == "DENY"
    assert resp["X-Content-Type-Options"] == "nosniff"
    assert resp["Referrer-Policy"] == "same-origin"
    assert resp["X-Request-ID"].startswith("req_")


@allure.title("TC-SEC-002: A01 CSRF token required on state-changing forms")
@pytest.mark.tc("TC-SEC-002")
@pytest.mark.p1
def test_csrf_enforced(db, student, password):
    strict = Client(enforce_csrf_checks=True)
    resp = strict.post(reverse("accounts:login"), {"email": student.email, "password": password})
    assert resp.status_code == 403


@allure.title("TC-SEC-003: A07 Session cookie is HttpOnly and SameSite=Lax")
@pytest.mark.tc("TC-SEC-003")
def test_session_cookie_flags(client, student, password):
    client.post(reverse("accounts:login"), {"email": student.email, "password": password})
    cookie = client.cookies["sessionid"]
    assert cookie["httponly"] is True
    assert cookie["samesite"] == "Lax"


@allure.title("TC-SEC-004: A04 Login API is rate limited (429 after the limit)")
@pytest.mark.tc("TC-SEC-004")
@pytest.mark.p1
def test_login_rate_limit(api_client, student, monkeypatch):
    monkeypatch.setattr(ScopedRateThrottle, "THROTTLE_RATES", {"login": "3/min"})
    cache.clear()
    try:
        codes = [
            api_client.post(
                reverse("api-login"),
                {"email": student.email, "password": "Wrong#1234"},  # pragma: allowlist secret
                format="json",
            ).status_code
            for _ in range(4)
        ]
    finally:
        cache.clear()
    assert codes[:3] == [401, 401, 401]
    assert codes[3] == 429


@allure.title("TC-SEC-005: A02 Tampered JWT is rejected")
@pytest.mark.tc("TC-SEC-005")
def test_tampered_jwt_rejected(api_client, student, password):
    access = api_client.post(
        reverse("api-login"), {"email": student.email, "password": password}, format="json"
    ).json()["access"]
    header, payload, signature = access.split(".")
    forged = f"{header}.{payload}.{signature[:-4]}AAAA"
    api_client.credentials(HTTP_AUTHORIZATION=f"Bearer {forged}")
    assert api_client.get(reverse("api-me")).status_code == 401


@allure.title("TC-SEC-006: A02 Passwords are hashed with Argon2 in real settings")
@pytest.mark.tc("TC-SEC-006")
def test_argon2_is_the_production_hasher():
    from campuscare.settings import base

    assert base.PASSWORD_HASHERS[0].endswith("Argon2PasswordHasher")


@allure.title("TC-SEC-007: A03 Injection-style search text is handled safely")
@pytest.mark.tc("TC-SEC-007")
@pytest.mark.parametrize(
    "payload", ["' OR 1=1 --", '"; DROP TABLE complaints_complaint; --', "%' AND '1'='1"]
)
def test_search_injection_is_inert(auth_api, submitted, payload):
    resp = auth_api.get(reverse("api-complaints"), {"search": payload})
    assert resp.status_code == 200
    assert resp.json()["count"] == 0


@allure.title("TC-SEC-008: A03 User text is escaped in pages (stored XSS)")
@pytest.mark.tc("TC-SEC-008")
@pytest.mark.p1
def test_stored_xss_is_escaped(client, make_complaint, student):
    c = make_complaint(
        title="<script>alert(1)</script> lab",
        description="<img src=x onerror=alert(1)> The projector in lab 4 flickers all day long.",
    )
    client.force_login(student)
    page = client.get(reverse("complaints:detail", args=[c.pk])).content.decode()
    assert "<script>alert(1)</script>" not in page
    assert "&lt;script&gt;alert(1)&lt;/script&gt;" in page
    assert "<img src=x onerror" not in page


@allure.title("TC-SEC-009: A05 Errors do not leak technical details")
@pytest.mark.tc("TC-SEC-009")
def test_404_page_is_friendly(client, db):
    resp = client.get("/does-not-exist/")
    body = resp.content.decode()
    assert resp.status_code == 404
    assert "Traceback" not in body
    assert "settings" not in body.lower()


@allure.title("TC-SEC-010: A01 API objects of other users are invisible (IDOR)")
@pytest.mark.tc("TC-SEC-010")
@pytest.mark.p1
def test_idor_on_comments_and_transitions(api_client, submitted, student2, staff_user):
    api_client.force_authenticate(user=student2)
    assert api_client.get(reverse("api-complaint-comments", args=[submitted.pk])).status_code == 404
    resp = api_client.post(
        reverse("api-complaint-transition", args=[submitted.pk]),
        {"to_status": "CLOSED"},
        format="json",
    )
    assert resp.status_code == 404


@allure.title("TC-SEC-011: A01 Mass assignment - students cannot set Critical or a department")
@pytest.mark.tc("TC-SEC-011")
def test_no_mass_assignment(auth_api, categories):
    resp = auth_api.post(
        reverse("api-complaints"),
        {
            "title": "Wi-Fi keeps dropping in library",
            "description": "The library Wi-Fi disconnects every few minutes on the second floor.",
            "category": str(categories["IT"].pk),
            "priority": "CRITICAL",
            "status": "RESOLVED",
            "department": "hack",
        },
        format="json",
    )
    assert resp.status_code == 400
    assert "priority" in resp.json()["error"]["details"]


@allure.title("TC-SEC-012: A09 Status changes are written to the audit log with IP")
@pytest.mark.tc("TC-SEC-012")
def test_audit_trail_with_ip(client, submitted, dh_it, staff_user):
    from apps.administration.models import AuditLog

    client.force_login(dh_it)
    client.post(
        reverse("complaints:status", args=[submitted.pk]),
        {"to_status": "ASSIGNED", "assignee": str(staff_user.pk)},
        REMOTE_ADDR="10.1.2.3",
    )
    entry = AuditLog.objects.filter(target=submitted.reference_no).latest("created_at")
    assert entry.actor == dh_it
    assert entry.ip_address == "10.1.2.3"
