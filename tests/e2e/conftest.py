"""E2E fixtures: Playwright against pytest-django's live_server. Screenshots on failure go to Allure."""

import contextlib

import allure
import pytest

from tests.factories import DepartmentFactory, UserFactory

from .pages.complaint_pages import (
    ComplaintDetailPage,
    MyComplaintsPage,
    NewComplaintPage,
    QueuePage,
)
from .pages.dashboard_page import DashboardPage
from .pages.forgot_page import ForgotPasswordPage, ResetPasswordPage
from .pages.login_page import LoginPage
from .pages.register_page import RegisterPage


@pytest.fixture
def app_url(live_server) -> str:
    """Every E2E test runs against pytest-django's live server with its own test database."""
    return live_server.url


@pytest.fixture
def e2e_dept(transactional_db):
    return DepartmentFactory(name="Computer Science", code="cs", handles_complaints=False)


@pytest.fixture
def e2e_student(e2e_dept):
    return UserFactory(email="student1@campus.edu.pk", full_name="Ayesha Khan", department=e2e_dept)


@pytest.fixture
def login_page(page, app_url):
    return LoginPage(page, app_url)


@pytest.fixture
def register_page(page, app_url):
    return RegisterPage(page, app_url)


@pytest.fixture
def dashboard_page(page, app_url):
    return DashboardPage(page, app_url)


@pytest.fixture
def forgot_page(page, app_url):
    return ForgotPasswordPage(page, app_url)


@pytest.fixture
def reset_page(page, app_url):
    return ResetPasswordPage(page, app_url)


@pytest.fixture
def new_complaint_page(page, app_url):
    return NewComplaintPage(page, app_url)


@pytest.fixture
def complaint_page(page, app_url):
    return ComplaintDetailPage(page, app_url)


@pytest.fixture
def queue_page(page, app_url):
    return QueuePage(page, app_url)


@pytest.fixture
def my_complaints_page(page, app_url):
    return MyComplaintsPage(page, app_url)


@pytest.hookimpl(hookwrapper=True)
def pytest_runtest_makereport(item, call):
    outcome = yield
    rep = outcome.get_result()
    if rep.when == "call" and rep.failed and "page" in item.funcargs:
        with contextlib.suppress(Exception):  # best effort
            allure.attach(
                item.funcargs["page"].screenshot(full_page=True),
                name="failure-screenshot",
                attachment_type=allure.attachment_type.PNG,
            )
