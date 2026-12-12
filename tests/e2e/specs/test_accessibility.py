"""Accessibility (WCAG 2.1 AA) with axe-core on the main signed-in pages (constitution Art. 8.4)."""

import allure
import pytest

from tests.e2e.pages.base_page import BasePage

pytestmark = [
    pytest.mark.e2e,
    pytest.mark.accessibility,
    allure.epic("Non-functional"),
    allure.feature("Accessibility"),
]

PASSWORD = "Sprint#Ready26"  # pragma: allowlist secret


def _scan(page, app_url, path, name):
    p = BasePage(page, app_url)
    p.page.goto(app_url + path)
    return p.check_accessibility(name)


@allure.title("TC-ACC-010: Student pages have no critical or serious axe violations")
@pytest.mark.tc("TC-ACC-010")
@pytest.mark.parametrize(
    ("path", "name"),
    [
        ("/home/", "student-dashboard"),
        ("/complaints/", "my-complaints"),
        ("/notifications/", "notifications"),
        ("/accounts/profile/", "profile"),
    ],
)
def test_student_pages(login_page, page, app_url, student, submitted, path, name):
    login_page.open().login(student.email, PASSWORD)
    page.wait_for_url("**/home/")
    assert _scan(page, app_url, path, name) == []


@allure.title("TC-ACC-011: Complaint detail page has no critical or serious axe violations")
@pytest.mark.tc("TC-ACC-011")
def test_complaint_detail(login_page, page, app_url, student, submitted):
    login_page.open().login(student.email, PASSWORD)
    page.wait_for_url("**/home/")
    assert _scan(page, app_url, f"/complaints/{submitted.pk}/", "complaint-detail") == []


@allure.title(
    "TC-ACC-012: Staff queue and head's assign view have no critical or serious axe violations"
)
@pytest.mark.tc("TC-ACC-012")
def test_staff_pages(login_page, page, app_url, dh_it, submitted):
    login_page.open().login(dh_it.email, PASSWORD)
    page.wait_for_url("**/home/")
    assert _scan(page, app_url, "/complaints/queue/", "queue") == []
    assert _scan(page, app_url, f"/complaints/{submitted.pk}/", "assign-view") == []
