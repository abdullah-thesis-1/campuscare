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
