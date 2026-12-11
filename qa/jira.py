"""Minimal Jira client used by the defect agent (same env vars as scripts/jira_sync.py)."""

from __future__ import annotations

import os
from typing import Any

import requests


class JiraError(Exception):
    pass


class Jira:
    def __init__(self, project: str = "CC") -> None:
        missing = [v for v in ("JIRA_URL", "JIRA_EMAIL", "JIRA_API_TOKEN") if not os.environ.get(v)]
        if missing:
            raise JiraError(f"Missing environment variables: {', '.join(missing)}")
        self.base = os.environ["JIRA_URL"].rstrip("/")
        self.project = project
        self.s = requests.Session()
        self.s.auth = (os.environ["JIRA_EMAIL"], os.environ["JIRA_API_TOKEN"])
        self.s.headers.update({"Accept": "application/json", "Content-Type": "application/json"})

    def call(self, method: str, path: str, **kw: Any) -> Any:
        r = self.s.request(method, self.base + path, timeout=30, **kw)
        if r.status_code >= 400:
            raise JiraError(f"{method} {path} -> {r.status_code}: {r.text[:300]}")
        return r.json() if r.content else None

    def key_for_label(self, label: str) -> str | None:
        jql = f'project = "{self.project}" AND labels = "{label}"'
        data = self.call(
            "POST",
            "/rest/api/3/search/jql",
            json={"jql": jql, "fields": ["summary"], "maxResults": 1},
        )
        issues = data.get("issues", [])
        return issues[0]["key"] if issues else None

    def create_bug(self, fields: dict[str, Any]) -> str:
        body = {"project": {"key": self.project}, "issuetype": {"name": "Bug"}, **fields}
        try:
            return self.call("POST", "/rest/api/3/issue", json={"fields": body})["key"]
        except JiraError:
            body.pop("priority", None)  # some projects hide priority on create
            return self.call("POST", "/rest/api/3/issue", json={"fields": body})["key"]

    def link(self, bug: str, story: str) -> None:
        self.call(
            "POST",
            "/rest/api/3/issueLink",
            json={
                "type": {"name": "Relates"},
                "inwardIssue": {"key": bug},
                "outwardIssue": {"key": story},
            },
        )

    def browse(self, key: str) -> str:
        return f"{self.base}/browse/{key}"
