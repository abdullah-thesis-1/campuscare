"""Server-rendered page tests with Django's test client (fast, no browser)."""

import allure
import pytest
from django.urls import reverse

pytestmark = [
    pytest.mark.integration,
    pytest.mark.auth,
    pytest.mark.django_db,
    allure.epic("Accounts"),
    allure.feature("Web pages"),
]


@pytest.mark.tc("TC-AUTH-090")
def test_login_page_renders_testids(client):
    html = client.get(reverse("accounts:login")).content.decode()
    for tid in (
        "login-email-input",
        "login-password-input",
        "login-submit-btn",
        "login-forgot-link",
    ):
        assert f'data-testid="{tid}"' in html


@pytest.mark.tc("TC-AUTH-091")
@pytest.mark.smoke
def test_login_redirects_to_home(client, student, password):
    resp = client.post(reverse("accounts:login"), {"email": student.email, "password": password})
    assert resp.status_code == 302
    assert resp["Location"] == reverse("core:home")


@pytest.mark.tc("TC-AUTH-092")
def test_login_failure_counter_saved_through_web(client, student):
    client.post(reverse("accounts:login"), {"email": student.email, "password": "Wrong#1234"})
    student.refresh_from_db()
    assert student.failed_login_count == 1


@pytest.mark.tc("TC-AUTH-093")
@pytest.mark.security
def test_open_redirect_blocked(client, student, password):
    resp = client.post(
        reverse("accounts:login") + "?next=//evil.example.com",
        {"email": student.email, "password": password},
    )
    assert resp["Location"] == reverse("core:home")


@pytest.mark.tc("TC-AUTH-094")
def test_remember_me_extends_session(client, student, password):
    client.post(
        reverse("accounts:login"),
        {"email": student.email, "password": password, "remember_me": "on"},
    )
    assert client.session.get_expiry_age() == 14 * 24 * 60 * 60


@pytest.mark.tc("TC-AUTH-095")
@pytest.mark.p1
def test_register_flow_redirects_to_verify_sent(client, academic_dept):
    resp = client.post(
        reverse("accounts:register"),
        {
            "full_name": "Ayesha Khan",
            "email": "ayesha.khan@campus.edu.pk",
            "student_id": "22BSCS-0456",
            "phone": "",
            "department": str(academic_dept.pk),
            "password": "Sprint#Ready26",
            "password_confirm": "Sprint#Ready26",
            "accept_terms": "on",
        },
    )
    assert resp.status_code == 302
    assert resp["Location"] == reverse("accounts:verify_sent")


@pytest.mark.tc("TC-AUTH-096")
def test_register_password_mismatch_shows_error(client, academic_dept):
    resp = client.post(
        reverse("accounts:register"),
        {
            "full_name": "Ayesha Khan",
            "email": "ayesha.khan@campus.edu.pk",
            "student_id": "22BSCS-0456",
            "department": str(academic_dept.pk),
            "password": "Sprint#Ready26",
            "password_confirm": "Campus#2027",
            "accept_terms": "on",
        },
    )
    assert resp.status_code == 200
    assert "Passwords don&#x27;t match." in resp.content.decode()


@pytest.mark.tc("TC-RBAC-001")
@pytest.mark.rbac
def test_home_requires_login(client):
    resp = client.get(reverse("core:home"))
    assert resp.status_code == 302
    assert reverse("accounts:login") in resp["Location"]


@pytest.mark.tc("TC-RBAC-002")
@pytest.mark.rbac
@pytest.mark.parametrize(
    ("fixture", "heading"),
    [("student", "Welcome"), ("staff_user", "My queue"), ("admin_user", "Service analytics")],
)
def test_home_shows_role_dashboard(client, request, fixture, heading):
    client.force_login(request.getfixturevalue(fixture))
    assert heading in client.get(reverse("core:home"), follow=True).content.decode()


@pytest.mark.tc("TC-RBAC-003")
@pytest.mark.rbac
@pytest.mark.security
def test_student_cannot_open_django_admin(client, student):
    client.force_login(student)
    resp = client.get("/django-admin/")
    assert resp.status_code == 302  # redirected to admin login: is_staff is False


@pytest.mark.tc("TC-AUTH-097")
def test_logout_requires_post(client, student):
    client.force_login(student)
    assert client.get(reverse("accounts:logout")).status_code == 405
    assert client.post(reverse("accounts:logout")).status_code == 302


@pytest.mark.tc("TC-AUTH-098")
def test_profile_update(client, student):
    client.force_login(student)
    resp = client.post(
        reverse("accounts:profile"),
        {"action": "profile", "full_name": "Ayesha K. Khan", "phone": "03001234567"},
    )
    assert resp.status_code == 302
    student.refresh_from_db()
    assert student.full_name == "Ayesha K. Khan"


@pytest.mark.tc("TC-NTF-001")
@pytest.mark.notifications
def test_notifications_mark_all_read(client, student):
    from apps.notifications.services import notify

    notify(student, "One")
    notify(student, "Two")
    client.force_login(student)
    assert (
        'data-testid="notification-item"'
        in client.get(reverse("notifications:list")).content.decode()
    )
    client.post(reverse("notifications:read_all"))
    assert student.notifications.filter(read_at__isnull=True).count() == 0
