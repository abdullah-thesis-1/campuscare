from __future__ import annotations

from dataclasses import dataclass

import allure
from playwright.sync_api import Page

from .base_page import BasePage


@dataclass
class RegistrationData:
    full_name: str
    email: str
    student_id: str
    password: str
    department: str = "Computer Science"
    phone: str = ""
    confirm: str | None = None
    accept_terms: bool = True


class RegisterPage(BasePage):
    PATH = "/accounts/register/"
    HEADING = "Create your student account"

    def __init__(self, page: Page, base_url: str) -> None:
        super().__init__(page, base_url)
        self._name = page.get_by_test_id("register-name-input")
        self._email = page.get_by_test_id("register-email-input")
        self._sid = page.get_by_test_id("register-studentid-input")
        self._phone = page.get_by_test_id("register-phone-input")
        self._dept = page.get_by_test_id("register-department-select")
        self._pw = page.get_by_test_id("register-password-input")
        self._pw2 = page.get_by_test_id("register-confirm-password-input")
        self._terms = page.get_by_test_id("register-terms-checkbox")
        self._submit = page.get_by_test_id("register-submit-btn")

    @allure.step("Register a new student")
    def register(self, data: RegistrationData) -> RegisterPage:
        self._name.fill(data.full_name)
        self._email.fill(data.email)
        self._sid.fill(data.student_id)
        self._phone.fill(data.phone)
        self._dept.select_option(label=data.department)
        self._pw.fill(data.password)
        self._pw2.fill(data.confirm if data.confirm is not None else data.password)
        if data.accept_terms:
            self._terms.check()
        self._submit.click()
        return self

    def field_error(self, field: str):  # type: ignore[no-untyped-def]
        return self.page.get_by_test_id(f"{field}-error")
