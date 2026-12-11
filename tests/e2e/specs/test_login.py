import allure
import pytest
from playwright.sync_api import expect

pytestmark = [
    pytest.mark.e2e,
    pytest.mark.auth,
    allure.epic("Accounts"),
    allure.feature("Login (UI)"),
]


@allure.title("TC-AUTH-100: Student logs in and sees the dashboard")
@allure.severity(allure.severity_level.CRITICAL)
@pytest.mark.tc("TC-AUTH-100")
@pytest.mark.story("US-AUTH-003")
@pytest.mark.smoke
@pytest.mark.p1
def test_login_success(login_page, dashboard_page, e2e_student):
    login_page.open().verify_loaded()
    login_page.login(e2e_student.email, "Sprint#Ready26")
    expect(dashboard_page.heading).to_contain_text("Welcome, Ayesha Khan")
    expect(dashboard_page.nav("dashboard")).to_have_attribute("aria-current", "page")


@allure.title("TC-AUTH-101: Wrong password shows a generic error")
@pytest.mark.tc("TC-AUTH-101")
@pytest.mark.p1
def test_login_wrong_password(login_page, e2e_student):
    login_page.open().login(e2e_student.email, "Wrong#1234")
    expect(login_page.error).to_have_text("Email or password is incorrect.")


@allure.title("TC-AUTH-102: Third failure warns about the lock (BVA)")
@pytest.mark.tc("TC-AUTH-102")
def test_login_warns_before_lock(login_page, e2e_student):
    login_page.open()
    for _ in range(3):
        login_page.login(e2e_student.email, "Wrong#1234")
    expect(login_page.error).to_contain_text("2 attempts left before a 15-minute lock.")


@allure.title("TC-AUTH-103: Fifth failure locks the account")
@pytest.mark.tc("TC-AUTH-103")
@pytest.mark.security
def test_login_locks_after_five(login_page, e2e_student):
    login_page.open()
    for _ in range(5):
        login_page.login(e2e_student.email, "Wrong#1234")
    expect(login_page.error).to_contain_text("locked for 15 minutes")


@allure.title("TC-AUTH-104: Log out returns to the login page")
@pytest.mark.tc("TC-AUTH-104")
def test_logout(login_page, dashboard_page, e2e_student):
    login_page.open().login(e2e_student.email, "Sprint#Ready26")
    dashboard_page.logout()
    login_page.verify_loaded()
    expect(login_page.flash("info")).to_contain_text("logged out")


@allure.title("TC-ACC-001: Login page has no critical or serious axe violations")
@pytest.mark.tc("TC-ACC-001")
@pytest.mark.accessibility
def test_login_accessibility(login_page, transactional_db):
    login_page.open().verify_loaded()
    assert login_page.check_accessibility("login") == []
