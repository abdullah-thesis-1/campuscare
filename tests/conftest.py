"""Shared fixtures. E2E tests run against pytest-django's live_server, so no separate server is needed."""

import os
import platform

import allure
import pytest
from django.utils import timezone

from tests.factories import DepartmentFactory, UserFactory

os.environ.setdefault("DJANGO_ALLOW_ASYNC_UNSAFE", "true")  # Playwright's sync API + live_server

DEFAULT_PASSWORD = "Sprint#Ready26"


@pytest.fixture
def password() -> str:
    return DEFAULT_PASSWORD


@pytest.fixture
def academic_dept(db):
    return DepartmentFactory(name="Computer Science", code="cs", handles_complaints=False)


@pytest.fixture
def student(db, academic_dept):
    return UserFactory(
        email="student1@campus.edu.pk", full_name="Ayesha Khan", department=academic_dept
    )


@pytest.fixture
def unverified_student(db, academic_dept):
    return UserFactory(
        email="new.student@campus.edu.pk",
        email_verified_at=None,
        student_id="24BSSE-0120",
        department=academic_dept,
    )


@pytest.fixture
def staff_user(db):
    it = DepartmentFactory(name="IT Support", code="it")
    return UserFactory(
        email="staff.it1@campus.edu.pk",
        full_name="Bilal Ahmed",
        role="STAFF",
        student_id=None,
        staff_id="STF-0101",
        department=it,
    )


@pytest.fixture
def admin_user(db):
    return UserFactory(
        email="admin@campus.edu.pk",
        full_name="Sana Rauf",
        role="ADMIN",
        student_id=None,
        staff_id="STF-0001",
        is_staff=True,
        is_superuser=True,
    )


@pytest.fixture
def api_client():
    from rest_framework.test import APIClient

    return APIClient()


@pytest.fixture
def auth_api(api_client, student):
    api_client.force_authenticate(user=student)
    return api_client


@pytest.fixture(autouse=True)
def _allure_environment(request):
    """Write environment.properties once per run for the Allure report."""
    results = request.config.getoption("--alluredir", default=None)
    if results and not getattr(request.config, "_cc_env_written", False):
        os.makedirs(results, exist_ok=True)
        with open(os.path.join(results, "environment.properties"), "w", encoding="utf-8") as fh:
            fh.write(
                f"Python={platform.python_version()}\nOS={platform.system()} {platform.release()}\n"
                f"Build={os.environ.get('GITHUB_RUN_NUMBER', 'local')}\n"
                f"Commit={os.environ.get('GITHUB_SHA', 'local')[:8]}\nRun={timezone.now():%Y-%m-%d %H:%M}\n"
            )
        request.config._cc_env_written = True


@pytest.fixture(autouse=True)
def _allure_traceability(request):
    """Copy tc/req/story markers into Allure labels so every result traces to the YAML catalogue and RTM."""
    for name in ("tc", "req", "story"):
        for m in request.node.iter_markers(name):
            allure.dynamic.label(name, m.args[0])
            allure.dynamic.tag(m.args[0])


# ---------------------------------------------------------------- complaints (Sprint 2)


@pytest.fixture
def it_dept(db):
    return DepartmentFactory(name="IT Support", code="it")


@pytest.fixture
def dh_it(it_dept):
    head = UserFactory(
        email="dh.it@campus.edu.pk",
        full_name="Imran Qureshi",
        role="DEPT_HEAD",
        student_id=None,
        staff_id="STF-0007",
        department=it_dept,
    )
    it_dept.head = head
    it_dept.save(update_fields=["head"])
    return head


@pytest.fixture
def staff_user2(it_dept):
    return UserFactory(
        email="staff.it2@campus.edu.pk",
        full_name="Sara Iqbal",
        role="STAFF",
        student_id=None,
        staff_id="STF-0102",
        department=it_dept,
    )


@pytest.fixture
def student2(db, academic_dept):
    return UserFactory(
        email="student2@campus.edu.pk", full_name="Hamza Ali", department=academic_dept
    )


@pytest.fixture
def categories(it_dept):
    from apps.administration.models import Category, SLARule

    accounts = DepartmentFactory(name="Accounts", code="accounts")
    affairs = DepartmentFactory(name="Student Affairs", code="affairs")
    for prio, first, fix, business in (
        ("CRITICAL", 2, 24, False),
        ("HIGH", 8, 48, True),
        ("MEDIUM", 24, 40, True),
        ("LOW", 48, 80, True),
    ):
        SLARule.objects.get_or_create(
            priority=prio,
            defaults={
                "first_response_hours": first,
                "resolution_hours": fix,
                "business_hours_only": business,
            },
        )
    rows = {
        "IT": dict(default_department=it_dept),
        "Accounts / Fees": dict(default_department=accounts, allow_anonymous=False),
        "Harassment": dict(default_department=affairs, always_confidential=True),
        "Other": dict(default_department=affairs, needs_sub_label=True),
    }
    return {
        name: Category.objects.get_or_create(name=name, defaults=extra)[0]
        for name, extra in rows.items()
    }


VALID_COMPLAINT = {
    "title": "Wi-Fi keeps dropping in library",
    "description": "The library Wi-Fi disconnects every few minutes on the second floor since Monday.",
    "priority": "MEDIUM",
}


@pytest.fixture
def complaint_data():
    return dict(VALID_COMPLAINT)


@pytest.fixture
def make_complaint(categories, student):
    from apps.complaints import services

    def make(who=None, category="IT", **overrides):
        data = {**VALID_COMPLAINT, "category": categories[category], **overrides}
        return services.submit_complaint(who or student, **data)

    return make


@pytest.fixture
def submitted(make_complaint, dh_it, staff_user, staff_user2):
    return make_complaint()


@pytest.fixture
def assigned(submitted, dh_it, staff_user):
    from apps.complaints import services

    return services.transition(submitted, dh_it, "ASSIGNED", assignee=staff_user)


@pytest.fixture
def in_progress(assigned, staff_user):
    from apps.complaints import services

    return services.transition(assigned, staff_user, "IN_PROGRESS")


@pytest.fixture
def resolved(in_progress, staff_user):
    from apps.complaints import services

    return services.transition(
        in_progress,
        staff_user,
        "RESOLVED",
        note="Replaced the faulty access point and confirmed the signal is stable.",
    )
