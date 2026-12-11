"""Agent 3 - Test review agent.

Checks the designed test cases against the quality rules in the constitution before a person
approves them at Gate 2: every requirement covered, unique IDs, steps and expected results present,
boundaries tested where ranges exist, enough negative cases, no duplicates.
"""

from __future__ import annotations

from typing import Any

from qa.common import Run

NAME = "test-review-agent"
PASS_SCORE = 80
MIN_NEGATIVE_SHARE = 0.30


def _structure(cases: list[dict[str, Any]]) -> list[tuple[str, str, str]]:
    out = []
    ids = [c["id"] for c in cases]
    out += [
        ("major", "unique-id", f"{d} is used more than once")
        for d in sorted({i for i in ids if ids.count(i) > 1})
    ]
    for c in cases:
        if not c.get("steps"):
            out.append(("major", "steps", f"{c['id']} has no steps"))
        if not c.get("expected_results"):
            out.append(("major", "expected", f"{c['id']} has no expected result"))
        if c.get("technique") not in {"EP", "BVA", "DT", "ST", "UC"}:
            out.append(("minor", "technique", f"{c['id']} has an unknown technique"))
    titles = [c["title"].strip().lower() for c in cases]
    out += [
        ("minor", "duplicate", f"Duplicate title: {t[:80]}")
        for t in sorted({t for t in titles if titles.count(t) > 1})
    ]
    return out


def _coverage(
    requirements: list[dict[str, Any]], cases: list[dict[str, Any]]
) -> list[tuple[str, str, str]]:
    out = []
    covered = {rid for c in cases for rid in c.get("requirements", [])}
    out += [
        ("major", "coverage", f"{q['id']} has no test case")
        for q in requirements
        if q["id"] not in covered
    ]
    for q in requirements:
        has_bva = any(c["technique"] == "BVA" and q["id"] in c["requirements"] for c in cases)
        if any(ch.isdigit() for ch in q["text"]) and not has_bva:
            out.append(("minor", "bva", f"{q['id']} has numbers but no boundary test"))
    return out


def review(requirements: list[dict[str, Any]], cases: list[dict[str, Any]]) -> dict[str, Any]:
    raw = _structure(cases) + _coverage(requirements, cases)
    negatives = sum(1 for c in cases if c.get("polarity") in ("Negative", "Edge"))
    share = negatives / len(cases) if cases else 0
    if share < MIN_NEGATIVE_SHARE:
        raw.append(
            ("major", "negative-share", f"Only {share:.0%} negative or edge cases (need 30%)")
        )
    findings = [{"severity": s, "rule": r, "detail": d} for s, r, d in raw]
    penalty = sum(10 if f["severity"] == "major" else 2 for f in findings)
    score = max(0, 100 - penalty)
    covered = {rid for c in cases for rid in c.get("requirements", [])}
    return {
        "score": score,
        "passed": score >= PASS_SCORE,
        "cases": len(cases),
        "requirements": len(requirements),
        "coverage": round(
            100 * len(covered & {q["id"] for q in requirements}) / max(1, len(requirements))
        ),
        "negative_share": round(100 * share),
        "findings": findings,
    }


def run(r: Run) -> dict[str, Any]:
    reqs = r.read("01_requirements.json")["requirements"]
    cases = r.read("02_test_cases.yaml")
    result = review(reqs, cases)
    md = [
        f"# Test review for {r.target}",
        "",
        f"- Score: **{result['score']}/100** ({'pass' if result['passed'] else 'needs work'}, pass mark {PASS_SCORE})",
        f"- Requirement coverage: {result['coverage']}%",
        f"- Negative or edge cases: {result['negative_share']}%",
        f"- Cases reviewed: {result['cases']}",
        "",
        "## Findings",
        "",
    ]
    md += [f"- [{f['severity']}] {f['rule']}: {f['detail']}" for f in result["findings"]] or [
        "- None."
    ]
    r.write("03_review.md", "\n".join(md) + "\n")
    r.write("03_review.json", result)
    r.log(NAME, "done", summary=f"score {result['score']}/100, {len(result['findings'])} findings")
    return result
