"""Agent 6 - Failure analysis agent.

Classifies every failed test so that only real product bugs become defects:
PRODUCT_BUG (assertion on app behaviour), TEST_CODE (broken test or import), LOCATOR_OR_TIMING
(UI selector or wait), ENVIRONMENT (database, network, missing browser) and FLAKY (passed on rerun).
"""

from __future__ import annotations

import re
from typing import Any

from qa.common import Run

NAME = "failure-analysis-agent"

RULES: list[tuple[str, re.Pattern[str], str]] = [
    ("ENVIRONMENT", re.compile(r"OperationalError|could not connect|Connection refused|ConnectionError|"
     r"Executable doesn't exist|playwright install|No such file or directory.*chrom", re.I),
     "Database, network or browser is not available. Check Docker, .env and `playwright install`."),
    ("TEST_CODE", re.compile(r"ImportError|ModuleNotFoundError|SyntaxError|NameError|fixture '.+' not found|"
     r"TypeError: .*(argument|positional)|AttributeError: module", re.I),
     "The test itself is broken (import, fixture or call signature). Fix the test, not the app."),
    ("LOCATOR_OR_TIMING", re.compile(r"TimeoutError|Timeout \d+ms exceeded|waiting for (locator|get_by)|"
     r"strict mode violation|element is not (visible|attached)", re.I),
     "The UI element was not found in time. Check data-testid, page flow or waits before raising a bug."),
    ("PRODUCT_BUG", re.compile(r"AssertionError|assert |Expected|DID NOT RAISE|ValidationError|"
     r"IntegrityError|status_code|Internal Server Error|500", re.I),
     "The app behaved differently from the expected result. Draft a defect."),
]  # fmt: skip


def classify(failure: dict[str, Any], flaky: set[str]) -> tuple[str, str]:
    if failure["nodeid"] in flaky:
        return "FLAKY", "Passed when re-run. Quarantine and investigate timing or shared state."
    text = f"{failure['message']}\n{failure['detail']}"
    for category, pattern, advice in RULES:
        if pattern.search(text):
            return category, advice
    return "UNKNOWN", "Could not classify automatically. A person should look at the trace."


def short_error(failure: dict[str, Any]) -> str:
    lines = [ln.strip() for ln in failure["detail"].splitlines() if ln.strip().startswith("E ")]
    return (" ".join(ln[1:].strip() for ln in lines[:3]) or failure["message"])[:300]


def run(r: Run) -> dict[str, Any]:
    summary = r.read("05_execution/summary.json")
    flaky = set(summary.get("flaky", []))
    analysed = []
    for f in summary["results"]:
        if f["outcome"] not in ("failed", "error"):
            continue
        category, advice = classify(f, flaky)
        analysed.append(
            {"nodeid": f["nodeid"], "category": category, "error": short_error(f), "advice": advice}
        )
    by_category: dict[str, int] = {}
    for a in analysed:
        by_category[a["category"]] = by_category.get(a["category"], 0) + 1
    r.write("06_failures.json", {"failures": analysed, "by_category": by_category})
    r.log(NAME, "done", summary=f"{len(analysed)} failures {by_category or ''}".strip())
    return {"failures": len(analysed), "by_category": by_category}
