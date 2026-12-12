"""Complaint journeys in a real browser (Page Object Model)."""

import re

import allure
import pytest
from playwright.sync_api import expect

from apps.complaints.models import Complaint

pytestmark = [
    pytest.mark.e2e,
    pytest.mark.complaints,
    allure.epic("Complaints"),
    allure.feature("Complaint journey (UI)"),
]

PASSWORD = "Sprint#Ready26"  # pragma: allowlist secret
TITLE = "Wi-Fi keeps dropping in library"
DESCRIPTION = "The library Wi-Fi disconnects every few minutes on the second floor since Monday."


def _login(login_page, email):
    login_page.open().login(email, PASSWORD)
    # Wait until the login POST has finished and the session cookie is set before navigating away.
    # Chromium and Firefox are fast enough without this; WebKit cancels the login if we navigate early.
    login_page.page.wait_for_url(re.compile(r"/(home|complaints)/"))


@allure.title(
    "TC-CE2E-001: Student submits, head assigns, staff resolves, student confirms and rates"
)
@allure.severity(allure.severity_level.BLOCKER)
@pytest.mark.tc("TC-CE2E-001")
@pytest.mark.story("US-CMP-001")
@pytest.mark.smoke
@pytest.mark.p1
def test_full_complaint_lifecycle(
    login_page,
    dashboard_page,
    new_complaint_page,
    complaint_page,
    queue_page,
    student,
    dh_it,
    staff_user,
    categories,
):
    with allure.step("Student submits a complaint"):
        _login(login_page, student.email)
        new_complaint_page.open().verify_loaded()
        new_complaint_page.fill(
            TITLE, DESCRIPTION, category="IT", priority="HIGH", location="Library 2nd floor"
        )
        new_complaint_page.submit()
        expect(complaint_page.heading).to_have_text(TITLE)
        expect(complaint_page.status).to_have_text("Submitted")
        ref = complaint_page.reference.inner_text()
        dashboard_page.logout()

    with allure.step("Department head assigns it"):
        _login(login_page, dh_it.email)
        queue_page.open()
        queue_page.open_complaint(ref)
        complaint_page.act("assign", assignee_id=str(staff_user.pk))
        expect(complaint_page.status).to_have_text("Assigned")
        expect(complaint_page.assignee).to_have_text(staff_user.full_name)
        dashboard_page.logout()

    with allure.step("Staff starts work and resolves it"):
        _login(login_page, staff_user.email)
        expect(queue_page.rows.filter(has_text=ref)).to_have_count(1)
        queue_page.open_complaint(ref)
        complaint_page.act("start-work")
        expect(complaint_page.status).to_have_text("In progress")
        complaint_page.act(
            "mark-resolved", note="Replaced the faulty access point on the second floor."
        )
        expect(complaint_page.status).to_have_text("Resolved")
        dashboard_page.logout()

    with allure.step("Student confirms and rates 5"):
        _login(login_page, student.email)
        complaint_page.page.goto(
            f"{complaint_page.base_url}/complaints/{Complaint.objects.get().pk}/"
        )
        expect(complaint_page.resolution).to_contain_text("faulty access point")
        complaint_page.act("confirm-and-close", rating=5)
        expect(complaint_page.status).to_have_text("Closed")
        expect(complaint_page.timeline.locator("li")).to_have_count(5)


@allure.title("TC-CE2E-002: Form shows inline errors for short title and description")
@pytest.mark.tc("TC-CE2E-002")
@pytest.mark.p2
def test_new_complaint_validation(login_page, new_complaint_page, student, categories):
    _login(login_page, student.email)
    new_complaint_page.open()
    new_complaint_page.fill("Too short", "Also short", category="IT")
    new_complaint_page.submit()
    expect(new_complaint_page.error_summary).to_be_visible()
    expect(new_complaint_page.field_error("title")).to_contain_text("10 to 100")
    expect(new_complaint_page.field_error("description")).to_contain_text("30 to 2000")


@allure.title("TC-CE2E-003: AI suggests the category and priority; student accepts it")
@pytest.mark.tc("TC-CE2E-003")
@pytest.mark.ai
@pytest.mark.p2
def test_ai_suggestion_fills_the_form(login_page, new_complaint_page, student, categories):
    _login(login_page, student.email)
    new_complaint_page.open()
    new_complaint_page.fill(
        "Wi-Fi not working in hostel",
        "The wifi network in hostel block C is not working since morning.",
    )
    expect(new_complaint_page.suggestion).to_be_visible(timeout=5000)
    expect(new_complaint_page.suggestion).to_contain_text("IT")
    new_complaint_page.use_suggestion.click()
    expect(new_complaint_page.category).to_have_value(str(categories["IT"].pk))
    expect(new_complaint_page.priority).to_have_value("MEDIUM")


@allure.title("TC-CE2E-004: Harassment forces the confidential box on")
@pytest.mark.tc("TC-CE2E-004")
@pytest.mark.security
def test_harassment_forces_confidential(login_page, new_complaint_page, student, categories):
    _login(login_page, student.email)
    new_complaint_page.open()
    new_complaint_page.category.select_option(label="Harassment")
    expect(new_complaint_page.confidential).to_be_checked()
    expect(new_complaint_page.confidential).to_be_disabled()


@allure.title("TC-CE2E-005: Student cannot open the staff queue")
@pytest.mark.tc("TC-CE2E-005")
@pytest.mark.rbac
def test_student_blocked_from_queue(login_page, queue_page, student, categories):
    _login(login_page, student.email)
    queue_page.open()
    expect(queue_page.page.get_by_role("heading", level=1)).to_have_text("You don't have access")


@allure.title("TC-ACC-003: New complaint page has no critical or serious axe violations")
@pytest.mark.tc("TC-ACC-003")
@pytest.mark.accessibility
def test_new_complaint_accessibility(login_page, new_complaint_page, student, categories):
    _login(login_page, student.email)
    new_complaint_page.open().verify_loaded()
    assert new_complaint_page.check_accessibility("new-complaint") == []
