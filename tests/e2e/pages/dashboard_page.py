from __future__ import annotations

from playwright.sync_api import Page

from .base_page import BasePage


class DashboardPage(BasePage):
    PATH = "/home/"

    def __init__(self, page: Page, base_url: str) -> None:
        super().__init__(page, base_url)
        self.heading = page.get_by_test_id("dashboard-heading")
        self.bell = page.get_by_test_id("topbar-bell")
        self.user_menu = page.get_by_test_id("topbar-user")
        self._logout = page.get_by_test_id("nav-logout")

    def nav(self, label_slug: str):  # type: ignore[no-untyped-def]
        return self.page.get_by_test_id(f"nav-{label_slug}")

    def logout(self) -> None:
        self._logout.click()
        # Wait for the logout POST to finish (WebKit cancels it if the test navigates straight away).
        self.page.wait_for_url("**/accounts/login/**")
