import re

import allure
import pytest
from django.core import mail
from playwright.sync_api import expect

from tests.e2e.pages.register_page import RegistrationData

pytestmark = [pytest.mark.e2e, pytest.mark.auth, allure.epic("Accounts")]


def _link(body: str) -> str:
    return re.search(r"https?://\S+", body).group(0)


@allure.feature("Registration (UI)")
@allure.title("TC-AUTH-110: Register, confirm email from the inbox, then log in")
@allure.severity(allure.severity_level.CRITICAL)
@pytest.mark.tc("TC-AUTH-110")
@pytest.mark.story("US-AUTH-001")
@pytest.mark.smoke
@pytest.mark.p1
def test_register_verify_login(
    register_page, login_page, dashboard_page, page, e2e_dept, live_server
):
    register_page.open().verify_loaded()
    register_page.register(
        RegistrationData("Zara Ahmed", "zara.ahmed@campus.edu.pk", "24BSSE-0120", "Sprint#Ready26")
    )
    expect(page.get_by_test_id("verify-email")).to_have_text("zara.ahmed@campus.edu.pk")
    link = _link(mail.outbox[-1].body).replace("http://localhost:8000", live_server.url)
    page.goto(link)
    expect(page.get_by_test_id("verify-result-ok")).to_be_visible()
    page.get_by_test_id("verify-login-btn").click()
    login_page.login("zara.ahmed@campus.edu.pk", "Sprint#Ready26")
    expect(dashboard_page.heading).to_contain_text("Welcome, Zara Ahmed")


@allure.feature("Registration (UI)")
@allure.title("TC-AUTH-111: Non-campus email is rejected (EP)")
@pytest.mark.tc("TC-AUTH-111")
def test_register_rejects_non_campus_email(register_page, e2e_dept):
    register_page.open()
    register_page.register(
        RegistrationData("Zara Ahmed", "zara@gmail.com", "24BSSE-0120", "Sprint#Ready26")
    )
    expect(register_page.field_error("email")).to_contain_text("@campus.edu.pk")


@allure.feature("Registration (UI)")
@allure.title("TC-AUTH-112: Weak password is rejected with the missing rules")
@pytest.mark.tc("TC-AUTH-112")
def test_register_weak_password(register_page, e2e_dept):
    register_page.open()
    register_page.register(
        RegistrationData("Zara Ahmed", "zara.ahmed@campus.edu.pk", "24BSSE-0120", "campus2026")
    )
    expect(register_page.field_error("password")).to_contain_text("uppercase letter")


@allure.feature("Password reset (UI)")
@allure.title("TC-AUTH-113: Forgot password, reset from email, log in with the new password")
@pytest.mark.tc("TC-AUTH-113")
@pytest.mark.p1
def test_forgot_and_reset(
    forgot_page, reset_page, login_page, dashboard_page, page, e2e_student, live_server
):
    forgot_page.open().verify_loaded()
    forgot_page.request_reset(e2e_student.email)
    expect(forgot_page.sent).to_be_visible()
    page.goto(_link(mail.outbox[-1].body).replace("http://localhost:8000", live_server.url))
    reset_page.verify_loaded()
    reset_page.set_password("Fresh#Start2027")
    login_page.verify_loaded()
    login_page.login(e2e_student.email, "Fresh#Start2027")
    expect(dashboard_page.heading).to_be_visible()


@allure.feature("Registration (UI)")
@allure.title("TC-ACC-002: Register page has no critical or serious axe violations")
@pytest.mark.tc("TC-ACC-002")
@pytest.mark.accessibility
def test_register_accessibility(register_page, e2e_dept):
    register_page.open().verify_loaded()
    assert register_page.check_accessibility("register") == []
