"""Base page object: navigation, waits and accessibility scan. No assertions except verify_loaded()."""

from __future__ import annotations

import json

import allure
from playwright.sync_api import Page, expect


class BasePage:
    PATH = "/"
    HEADING = ""

    def __init__(self, page: Page, base_url: str) -> None:
        self.page = page
        self.base_url = base_url.rstrip("/")

    def open(self) -> BasePage:
        with allure.step(f"Open {self.PATH}"):
            self.page.goto(self.base_url + self.PATH)
        return self

    def verify_loaded(self) -> BasePage:
        if self.HEADING:
            expect(self.page.get_by_role("heading", level=1)).to_contain_text(self.HEADING)
        return self

    def flash(self, kind: str):  # type: ignore[no-untyped-def]
        return self.page.get_by_test_id(f"flash-{kind}")

    def check_accessibility(self, name: str) -> list[dict]:
        """Run axe-core and attach the report to Allure. Returns critical/serious violations."""
        from axe_playwright_python.sync_playwright import Axe

        results = Axe().run(self.page)
        allure.attach(
            json.dumps(results.response, indent=2),
            name=f"axe-{name}.json",
            attachment_type=allure.attachment_type.JSON,
        )
        return [
            v for v in results.response["violations"] if v.get("impact") in ("critical", "serious")
        ]
