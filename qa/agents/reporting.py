"""Agent 8 - Reporting agent.

Builds the run report (Markdown), the requirements traceability matrix (CSV: requirement ->
story -> test case -> script -> result) and metrics.json for the quality dashboard.
"""

from __future__ import annotations

import csv
import json
from typing import Any

from qa.common import Run

NAME = "reporting-agent"


def result_for(script: str | None, results: list[dict[str, Any]]) -> str:
    if not script:
        return "Not automated"
    outcomes = [x["outcome"] for x in results if x["nodeid"].split("[")[0] == script]
    if not outcomes:
        return "Not run"
    if any(o in ("failed", "error") for o in outcomes):
        return "Failed"
    if all(o == "skipped" for o in outcomes):
        return "Skipped"
    return "Passed"


def build_rtm(r: Run) -> list[dict[str, Any]]:
    reqs = r.read("01_requirements.json")["requirements"]
    cases = r.read("02_test_cases.yaml")
    exe = (
        r.read("05_execution/summary.json")
        if r.path("05_execution/summary.json").exists()
        else {"results": []}
    )
    rows = []
    for q in reqs:
        linked = [c for c in cases if q["id"] in c["requirements"]]
        for c in linked or [None]:
            rows.append(
                {
                    "requirement": q["id"],
                    "story": q["story"],
                    "criterion": q["text"],
                    "test_case": c["id"] if c else "",
                    "technique": c["technique"] if c else "",
                    "priority": c["priority"] if c else "",
                    "script": (c or {}).get("script", ""),
                    "result": result_for((c or {}).get("script"), exe["results"])
                    if c
                    else "No test",
                }
            )
    return rows


def run(r: Run) -> dict[str, Any]:
    rows = build_rtm(r)
    with r.path("08_rtm.csv").open("w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=list(rows[0].keys()) if rows else ["requirement"])
        writer.writeheader()
        writer.writerows(rows)

    req = r.read("01_requirements.json")
    review = r.read("03_review.json")
    auto = r.read("04_automation_map.json")
    exe = r.read("05_execution/summary.json")
    fail = r.read("06_failures.json")
    defects = r.read("07_defects.json")
    gates = r.state.get("gates", [])
    created = r.state.get("jira_bugs", [])
    covered_reqs = {row["requirement"] for row in rows if row["result"] == "Passed"}
    metrics = {
        "target": r.target,
        "run": r.folder.name,
        "requirements": len(req["requirements"]),
        "requirements_passing": len(covered_reqs),
        "test_cases": review["cases"],
        "review_score": review["score"],
        "automation_coverage": auto["coverage"],
        "executed": exe["total"],
        "passed": exe["passed"],
        "failed": exe["failed"] + exe["error"],
        "skipped": exe["skipped"],
        "pass_rate": exe["pass_rate"],
        "flaky": len(exe.get("flaky", [])),
        "failures_by_category": fail["by_category"],
        "defects_drafted": len(defects),
        "defects_created": len(created),
        "gates": gates,
    }
    r.write("08_metrics.json", metrics)

    md = [
        f"# AI testing workflow report - {r.target}",
        "",
        f"Run `{r.folder.name}`. Every number below comes from files in this folder.",
        "",
        "| Stage | Agent | Result |",
        "| --- | --- | --- |",
        f"| 1 | Requirement | {len(req['stories'])} stories, {len(req['requirements'])} requirements |",
        f"| 2 | Test design | {review['cases']} test cases |",
        f"| 3 | Test review | score {review['score']}/100, coverage {review['coverage']}% |",
        f"| 4 | Automation | {auto['coverage']}% mapped to existing tests, {auto['generated']} skeletons |",
        f"| 5 | Execution | {exe['total']} tests, pass rate {exe['pass_rate']}% |",
        f"| 6 | Failure analysis | {sum(fail['by_category'].values())} failures {json.dumps(fail['by_category'])} |",
        f"| 7 | Defects | {len(defects)} drafted, {len(created)} created in Jira |",
        f"| 8 | Reporting | RTM with {len(rows)} rows, {len(covered_reqs)}/{len(req['requirements'])} requirements passing |",
        "",
        "## Human gates",
        "",
        *[
            f"- Gate {g['gate']} ({g['name']}): **{g['decision']}** by {g['by']} at {g['at']}"
            for g in gates
        ],
        "",
        "## Jira bugs",
        "",
        *([f"- {b['key']}: {b['url']}" for b in created] or ["- None created in this run."]),
        "",
        "Files: 01_requirements.json, 01_open_questions.md, 02_test_cases.yaml, 03_review.md, "
        "04_automation_map.json, 05_execution/, 06_failures.json, 07_defects.md, 08_rtm.csv, 08_metrics.json, "
        "pipeline_log.jsonl",
        "",
    ]
    r.write("08_report.md", "\n".join(md))
    r.log(NAME, "done", summary=f"pass rate {exe['pass_rate']}%, RTM {len(rows)} rows")
    return metrics
