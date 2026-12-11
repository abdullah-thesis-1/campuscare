from __future__ import annotations

import allure
from playwright.sync_api import Page

from .base_page import BasePage


class ForgotPasswordPage(BasePage):
    PATH = "/accounts/password/forgot/"
    HEADING = "Forgot your password?"

    def __init__(self, page: Page, base_url: str) -> None:
        super().__init__(page, base_url)
        self._email = page.get_by_test_id("forgot-email-input")
        self._submit = page.get_by_test_id("forgot-submit-btn")
        self.sent = page.get_by_test_id("forgot-sent")

    @allure.step("Request reset for {email}")
    def request_reset(self, email: str) -> ForgotPasswordPage:
        self._email.fill(email)
        self._submit.click()
        return self


class ResetPasswordPage(BasePage):
    HEADING = "Set a new password"

    def __init__(self, page: Page, base_url: str) -> None:
        super().__init__(page, base_url)
        self._pw = page.get_by_test_id("reset-password-input")
        self._pw2 = page.get_by_test_id("reset-confirm-password-input")
        self._submit = page.get_by_test_id("reset-submit-btn")
        self.invalid = page.get_by_test_id("reset-invalid")

    @allure.step("Set new password")
    def set_password(self, password: str) -> ResetPasswordPage:
        self._pw.fill(password)
        self._pw2.fill(password)
        self._submit.click()
        return self
