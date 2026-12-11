"""Create the CampusCare backlog (planning/backlog.yaml) in Jira, safely and repeatably.

Reads JIRA_URL, JIRA_EMAIL and JIRA_API_TOKEN from environment variables, so the token is never
written in code or chat.

  python scripts/jira_sync.py                 # dry run: shows what would be created
  python scripts/jira_sync.py --apply         # create Epics and Stories, mark delivered ones Done
  python scripts/jira_sync.py --apply --sprints   # also create sprints and close Sprint 1 and 2

Running it again only creates what is missing: each issue carries its backlog ID as a label.
"""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path
from typing import Any

import requests
import yaml

ROOT = Path(__file__).resolve().parent.parent
BACKLOG = ROOT / "planning" / "backlog.yaml"
SPRINT_DATES = {  # name -> (start, end); delivered sprints are closed after their issues are Done
    1: ("2026-12-01T09:00:00.000+05:00", "2026-12-11T17:00:00.000+05:00"),
    2: ("2026-12-12T09:00:00.000+05:00", "2026-12-25T17:00:00.000+05:00"),
    3: ("2026-12-28T09:00:00.000+05:00", "2027-01-08T17:00:00.000+05:00"),
    4: ("2027-01-11T09:00:00.000+05:00", "2027-01-22T17:00:00.000+05:00"),
    5: ("2027-01-25T09:00:00.000+05:00", "2027-02-05T17:00:00.000+05:00"),
}
DONE_SPRINTS = {1, 2}


class Jira:
    def __init__(self, url: str, email: str, token: str, project: str) -> None:
        self.base = url.rstrip("/")
        self.project = project
        self.s = requests.Session()
        self.s.auth = (email, token)
        self.s.headers.update({"Accept": "application/json", "Content-Type": "application/json"})

    def call(self, method: str, path: str, **kw: Any) -> Any:
        r = self.s.request(method, self.base + path, timeout=30, **kw)
        if r.status_code >= 400:
            raise RuntimeError(f"{method} {path} -> {r.status_code}: {r.text[:400]}")
        return r.json() if r.content else None

    def find_by_label(self, label: str) -> str | None:
        jql = f'project = "{self.project}" AND labels = "{label}"'
        data = self.call(
            "POST",
            "/rest/api/3/search/jql",
            json={"jql": jql, "fields": ["summary"], "maxResults": 1},
        )
        issues = data.get("issues", [])
        return issues[0]["key"] if issues else None

    def story_points_field(self) -> str | None:
        for f in self.call("GET", "/rest/api/3/field"):
            if f.get("name") in ("Story point estimate", "Story Points"):
                return f["id"]
        return None

    def create(self, fields: dict[str, Any]) -> str:
        fields = {"project": {"key": self.project}, **fields}
        try:
            return self.call("POST", "/rest/api/3/issue", json={"fields": fields})["key"]
        except RuntimeError as err:
            # Some projects hide priority or story points on the create screen: retry without them.
            optional = [k for k in fields if k == "priority" or k.startswith("customfield_")]
            if not optional:
                raise
            print(f"   note: retrying without {', '.join(optional)} ({str(err)[:120]})")
            for k in optional:
                fields.pop(k)
            return self.call("POST", "/rest/api/3/issue", json={"fields": fields})["key"]

    def mark_done(self, key: str) -> bool:
        for t in self.call("GET", f"/rest/api/3/issue/{key}/transitions")["transitions"]:
            if t["to"]["statusCategory"]["key"] == "done":
                self.call(
                    "POST",
                    f"/rest/api/3/issue/{key}/transitions",
                    json={"transition": {"id": t["id"]}},
                )
                return True
        return False

    def board_id(self) -> int:
        data = self.call("GET", f"/rest/agile/1.0/board?projectKeyOrId={self.project}")
        if not data.get("values"):
            raise RuntimeError("No board found for the project.")
        return data["values"][0]["id"]

    def sprints(self, board: int) -> dict[str, dict[str, Any]]:
        data = self.call(
            "GET", f"/rest/agile/1.0/board/{board}/sprint?state=future,active,closed&maxResults=50"
        )
        return {s["name"]: s for s in data.get("values", [])}


def adf(story: str, acceptance: list[str], extra: str = "") -> dict[str, Any]:
    """Atlassian Document Format: story paragraph, acceptance criteria list, footer."""
    content: list[dict[str, Any]] = [
        {"type": "paragraph", "content": [{"type": "text", "text": story}]}
    ]
    if acceptance:
        content.append(
            {
                "type": "heading",
                "attrs": {"level": 3},
                "content": [{"type": "text", "text": "Acceptance criteria"}],
            }
        )
        content.append(
            {
                "type": "bulletList",
                "content": [
                    {
                        "type": "listItem",
                        "content": [
                            {"type": "paragraph", "content": [{"type": "text", "text": a}]}
                        ],
                    }
                    for a in acceptance
                ],
            }
        )
    if extra:
        content.append(
            {
                "type": "paragraph",
                "content": [{"type": "text", "text": extra, "marks": [{"type": "em"}]}],
            }
        )
    return {"type": "doc", "version": 1, "content": content}


def dry_run(epics: list[dict[str, Any]], stories: list[dict[str, Any]]) -> None:
    for e in epics:
        print(f"  EPIC  {e['id']:<12} {e['summary']}")
        for s in (s for s in stories if s["epic"] == e["id"]):
            print(f"    {s['status']:<5} S{s['sprint']}  {s['id']:<12} {s['summary']}")
    print("\nDry run only. Add --apply to create these in Jira.")


def sync_epics(jira: Jira, epics: list[dict[str, Any]]) -> dict[str, str]:
    keys: dict[str, str] = {}
    for e in epics:
        label = e["id"].lower()
        key = jira.find_by_label(label)
        if key:
            print(f"  exists  {key:<8} {e['id']}")
        else:
            key = jira.create(
                {
                    "issuetype": {"name": "Epic"},
                    "summary": e["summary"],
                    "description": adf(e["description"], []),
                    "labels": [label, "campuscare"],
                }
            )
            print(f"  created {key:<8} {e['id']}  {e['summary']}")
        keys[e["id"]] = key
    return keys


def sync_stories(jira: Jira, stories: list[dict[str, Any]], keys: dict[str, str]) -> None:
    sp_field = jira.story_points_field()
    for s in stories:
        label = s["id"].lower()
        key = jira.find_by_label(label)
        if key:
            print(f"  exists  {key:<8} {s['id']}")
        else:
            fields: dict[str, Any] = {
                "issuetype": {"name": "Story"},
                "summary": f"{s['id']}: {s['summary']}",
                "description": adf(
                    s["story"], s["acceptance"], f"Sprint {s['sprint']} - {s['points']} points"
                ),
                "labels": [label, f"sprint-{s['sprint']}", "campuscare"],
                "parent": {"key": keys[s["epic"]]},
                "priority": {"name": s["priority"]},
            }
            if sp_field:
                fields[sp_field] = s["points"]
            key = jira.create(fields)
            print(f"  created {key:<8} {s['id']}  {s['summary']}")
        keys[s["id"]] = key
        if s["status"] == "done" and not jira.mark_done(key):
            print(f"   note: no Done transition found for {key}")


def _close_sprint(jira: Jira, sprint: dict[str, Any], name: str, dates: tuple[str, str]) -> None:
    try:
        if sprint.get("state", "future") == "future":
            start, end = dates  # a sprint Jira created by itself has no dates yet
            jira.call(
                "POST",
                f"/rest/agile/1.0/sprint/{sprint['id']}",
                json={"state": "active", "startDate": start, "endDate": end},
            )
        jira.call("POST", f"/rest/agile/1.0/sprint/{sprint['id']}", json={"state": "closed"})
        print(f"          {name} started and completed")
    except RuntimeError as err:
        print(
            f"   note: could not close {name} automatically ({str(err)[:160]}). Complete it on the board."
        )


def sync_sprints(jira: Jira, stories: list[dict[str, Any]], keys: dict[str, str]) -> None:
    board = jira.board_id()
    existing = jira.sprints(board)
    for n, (start, end) in SPRINT_DATES.items():
        name = f"CC Sprint {n}"
        sprint = existing.get(name) or jira.call(
            "POST",
            "/rest/agile/1.0/sprint",
            json={"name": name, "originBoardId": board, "startDate": start, "endDate": end},
        )
        state = sprint.get("state", "future")
        members = [keys[s["id"]] for s in stories if s["sprint"] == n]
        if state != "closed" and members:
            jira.call(
                "POST", f"/rest/agile/1.0/sprint/{sprint['id']}/issue", json={"issues": members}
            )
        print(f"  sprint  {name}: {len(members)} stories ({state})")
        if n in DONE_SPRINTS and state != "closed":
            _close_sprint(jira, sprint, name, (start, end))


def main() -> int:
    p = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    p.add_argument("--apply", action="store_true", help="really create issues (default: dry run)")
    p.add_argument(
        "--sprints", action="store_true", help="also create sprints, close delivered ones"
    )
    p.add_argument("--project", default="CC")
    args = p.parse_args()

    backlog = yaml.safe_load(BACKLOG.read_text(encoding="utf-8"))
    epics, stories = backlog["epics"], backlog["stories"]
    total = sum(s["points"] for s in stories)
    print(f"Backlog: {len(epics)} epics, {len(stories)} stories, {total} story points")
    if not args.apply:
        dry_run(epics, stories)
        return 0

    missing = [v for v in ("JIRA_URL", "JIRA_EMAIL", "JIRA_API_TOKEN") if not os.environ.get(v)]
    if missing:
        print(f"Missing environment variables: {', '.join(missing)}. Open a new terminal first.")
        return 2
    env = os.environ
    jira = Jira(env["JIRA_URL"], env["JIRA_EMAIL"], env["JIRA_API_TOKEN"], args.project)
    keys = sync_epics(jira, epics)
    sync_stories(jira, stories, keys)
    if args.sprints:
        sync_sprints(jira, stories, keys)
    print(
        f"\nDone. Open {env['JIRA_URL'].rstrip('/')}/jira/software/projects/{args.project}/boards"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
