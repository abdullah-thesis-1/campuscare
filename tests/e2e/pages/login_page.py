from __future__ import annotations

import allure
from playwright.sync_api import Page

from .base_page import BasePage


class LoginPage(BasePage):
    PATH = "/accounts/login/"
    HEADING = "Welcome back"

    def __init__(self, page: Page, base_url: str) -> None:
        super().__init__(page, base_url)
        self._email = page.get_by_test_id("login-email-input")
        self._password = page.get_by_test_id("login-password-input")
        self._remember = page.get_by_test_id("login-remember-checkbox")
        self._submit = page.get_by_test_id("login-submit-btn")
        self._forgot = page.get_by_test_id("login-forgot-link")
        self._register_tab = page.get_by_test_id("login-register-tab")
        self.error = page.get_by_test_id("login-error")

    @allure.step("Log in as {email}")
    def login(self, email: str, password: str, remember: bool = False) -> LoginPage:
        self._email.fill(email)
        self._password.fill(password)
        if remember:
            self._remember.check()
        self._submit.click()
        return self

    def go_to_forgot(self) -> None:
        self._forgot.click()

    def go_to_register(self) -> None:
        self._register_tab.click()
