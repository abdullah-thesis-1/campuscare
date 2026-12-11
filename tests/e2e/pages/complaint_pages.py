"""Page objects for the complaint screens (Sprint 2)."""

from __future__ import annotations

import allure
from playwright.sync_api import Locator, Page

from .base_page import BasePage


class NewComplaintPage(BasePage):
    PATH = "/complaints/new/"
    HEADING = "New complaint"

    def __init__(self, page: Page, base_url: str) -> None:
        super().__init__(page, base_url)
        self.title = page.get_by_test_id("complaint-title-input")
        self.description = page.get_by_test_id("complaint-description-input")
        self.category = page.get_by_test_id("complaint-category-select")
        self.priority = page.get_by_test_id("complaint-priority-select")
        self.location = page.get_by_test_id("complaint-location-input")
        self.confidential = page.get_by_test_id("complaint-confidential-checkbox")
        self.anonymous = page.get_by_test_id("complaint-anonymous-checkbox")
        self.suggestion = page.get_by_test_id("ai-suggestion")
        self.use_suggestion = page.get_by_test_id("ai-use-suggestion-btn")
        self.error_summary = page.get_by_test_id("complaint-error-summary")
        self._submit = page.get_by_test_id("complaint-submit-btn")

    def field_error(self, name: str) -> Locator:
        return self.page.get_by_test_id(f"{name}-error")

    @allure.step("Fill the complaint form")
    def fill(
        self,
        title: str,
        description: str,
        category: str | None = None,
        priority: str | None = None,
        location: str = "",
    ) -> NewComplaintPage:
        self.title.fill(title)
        self.description.fill(description)
        if category:
            self.category.select_option(label=category)
        if priority:
            self.priority.select_option(value=priority)
        if location:
            self.location.fill(location)
        return self

    @allure.step("Submit the complaint")
    def submit(self) -> None:
        self._submit.click()


class ComplaintDetailPage(BasePage):
    def __init__(self, page: Page, base_url: str) -> None:
        super().__init__(page, base_url)
        self.reference = page.get_by_test_id("complaint-reference")
        self.heading = page.get_by_test_id("complaint-title")
        self.status = page.get_by_test_id("status-badge").first
        self.assignee = page.get_by_test_id("complaint-assignee")
        self.timeline = page.get_by_test_id("timeline")
        self.comments = page.get_by_test_id("comment-item")
        self.resolution = page.get_by_test_id("resolution-note")

    def action_form(self, slug: str) -> Locator:
        return self.page.get_by_test_id(f"action-{slug}-form")

    def act(
        self,
        slug: str,
        *,
        note: str = "",
        assignee_id: str = "",
        rating: int | None = None,
    ) -> ComplaintDetailPage:
        with allure.step(f"Action: {slug}"):
            form = self.action_form(slug)
            if assignee_id:
                form.get_by_test_id("assignee-select").select_option(value=assignee_id)
            if note:
                form.get_by_test_id("note-input").fill(note)
            if rating:
                form.get_by_test_id(f"rating-{rating}").check()
            form.get_by_test_id(f"action-{slug}-btn").click()
        return self

    @allure.step("Add a comment")
    def comment(self, text: str) -> None:
        self.page.get_by_test_id("comment-body-input").fill(text)
        self.page.get_by_test_id("comment-submit-btn").click()


class QueuePage(BasePage):
    PATH = "/complaints/queue/"

    def __init__(self, page: Page, base_url: str) -> None:
        super().__init__(page, base_url)
        self.rows = page.get_by_test_id("queue-row")
        self.empty = page.get_by_test_id("queue-empty")

    def open_complaint(self, reference_no: str) -> None:
        with allure.step(f"Open {reference_no} from the queue"):
            self.rows.filter(has_text=reference_no).get_by_test_id("queue-link").click()


class MyComplaintsPage(BasePage):
    PATH = "/complaints/"
    HEADING = "My complaints"

    def __init__(self, page: Page, base_url: str) -> None:
        super().__init__(page, base_url)
        self.rows = page.get_by_test_id("complaint-row")
        self.empty = page.get_by_test_id("complaints-empty")
