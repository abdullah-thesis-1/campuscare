"""Agent 7 - Defect agent.

Drafts a defect report for every failure classified as PRODUCT_BUG (or UNKNOWN), with steps to
reproduce, expected and actual result, severity, linked story and evidence. Drafts wait at Gate 3;
only approved drafts are created in Jira, and only when --jira is given.
"""

from __future__ import annotations

from typing import Any

from qa.agents.automation import index_tests
from qa.common import Run
from qa.jira import Jira, JiraError

NAME = "defect-agent"
DEFECT_CATEGORIES = {"PRODUCT_BUG", "UNKNOWN"}
JIRA_PRIORITY = {"S1": "Highest", "S2": "High", "S3": "Medium", "S4": "Low"}


def severity(markers: list[str]) -> str:
    if "security" in markers:
        return "S1"
    if "p1" in markers or "smoke" in markers:
        return "S2"
    if "p3" in markers:
        return "S4"
    return "S3"


def drafts(r: Run) -> list[dict[str, Any]]:
    failures = r.read("06_failures.json")["failures"]
    index = {t["nodeid"]: t for t in index_tests()}
    cases = (
        {c["id"]: c for c in r.read("02_test_cases.yaml")}
        if r.path("02_test_cases.yaml").exists()
        else {}
    )
    out = []
    for n, f in enumerate((f for f in failures if f["category"] in DEFECT_CATEGORIES), start=1):
        base = f["nodeid"].split("[")[0]
        info = index.get(
            base, {"tc": [], "stories": [], "markers": [], "title": base.split("::")[-1]}
        )
        case = next((c for c in cases.values() if c.get("script") == base), None)
        story = (info["stories"] or ([case["story"]] if case else []) or [r.target])[0]
        sev = severity(info["markers"])
        out.append(
            {
                "id": f"DEF-{r.folder.name[:15]}-{n:02d}",
                "title": f"{info['title'][:90]} - {f['error'][:80]}",
                "story": story,
                "test_cases": info["tc"] or ([case["id"]] if case else []),
                "severity": sev,
                "priority": JIRA_PRIORITY[sev],
                "steps": (case["steps"] if case else []) + [f'Run: pytest "{f["nodeid"]}"'],
                "expected": (case["expected_results"] if case else ["The test assertion passes"]),
                "actual": f["error"],
                "evidence": {
                    "test": f["nodeid"],
                    "junit": str(r.path("05_execution/junit.xml")),
                    "allure": str(r.path("05_execution/allure-results")),
                },
                "category": f["category"],
                "status": "Draft",
            }
        )
    return out


def to_markdown(items: list[dict[str, Any]]) -> str:
    if not items:
        return "# Defect drafts\n\nNo product bugs found in this run.\n"
    md = ["# Defect drafts", "", "Approve, edit or delete each draft at Gate 3.", ""]
    for d in items:
        md += [
            f"## {d['id']} [{d['severity']}] {d['title']}",
            f"- Story: {d['story']} | Test cases: {', '.join(d['test_cases']) or '-'} | Category: {d['category']}",
            "- Steps:",
            *[f"  {i}. {s}" for i, s in enumerate(d["steps"], 1)],
            f"- Expected: {'; '.join(d['expected'])}",
            f"- Actual: {d['actual']}",
            f"- Evidence: {d['evidence']['test']}",
            "",
        ]
    return "\n".join(md) + "\n"


def adf(d: dict[str, Any]) -> dict[str, Any]:
    def para(text: str) -> dict[str, Any]:
        return {"type": "paragraph", "content": [{"type": "text", "text": text}]}

    def items(lines: list[str]) -> dict[str, Any]:
        return {
            "type": "orderedList",
            "content": [{"type": "listItem", "content": [para(x)]} for x in lines],
        }

    return {
        "type": "doc",
        "version": 1,
        "content": [
            para(
                f"Found by the CampusCare AI testing workflow (run {d['id']}). Severity {d['severity']}."
            ),
            para("Steps to reproduce:"),
            items(d["steps"]),
            para("Expected: " + "; ".join(d["expected"])),
            para("Actual: " + d["actual"]),
            para(f"Evidence: {d['evidence']['test']} (JUnit and Allure results in the run folder)"),
        ],
    }


def create_in_jira(r: Run, approved: list[dict[str, Any]]) -> list[dict[str, Any]]:
    try:
        jira = Jira()
    except JiraError as err:
        r.log(NAME, "jira skipped", reason=str(err))
        return []
    created = []
    for d in approved:
        try:
            key = jira.create_bug(
                {
                    "summary": f"[{d['severity']}] {d['title']}"[:250],
                    "description": adf(d),
                    "labels": [
                        "defect",
                        "ai-drafted",
                        d["story"].lower(),
                        *[t.lower() for t in d["test_cases"]],
                    ],
                    "priority": {"name": d["priority"]},
                }
            )
            story_key = jira.key_for_label(d["story"].lower())
            if story_key:
                jira.link(key, story_key)
            created.append({"draft": d["id"], "key": key, "url": jira.browse(key)})
            r.log(
                NAME, "bug created", key=key, story=story_key, summary=f"{key} {jira.browse(key)}"
            )
        except JiraError as err:
            r.log(NAME, "bug not created", draft=d["id"], reason=str(err))
    return created


def run(r: Run) -> dict[str, Any]:
    items = drafts(r)
    r.write("07_defects.json", items)
    r.write("07_defects.md", to_markdown(items))
    r.log(NAME, "done", summary=f"{len(items)} defect drafts")
    return {"drafts": len(items)}
