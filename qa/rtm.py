"""Project-wide requirements traceability matrix (deliverable 3).

Row per acceptance criterion in planning/backlog.yaml:
requirement -> story -> epic -> test cases (from tests/test_cases/**) -> automated scripts -> latest result.
"""

from __future__ import annotations

import csv
import re
from collections import defaultdict
from pathlib import Path
from typing import Any

import yaml

from qa.agents.automation import index_tests
from qa.agents.reporting import result_for
from qa.common import TESTS, load_backlog

CATALOGUES = TESTS / "test_cases"


def load_catalogue(root: Path = CATALOGUES) -> list[dict[str, Any]]:
    """Every documented test case, unique by ID (later files win)."""
    cases: dict[str, dict[str, Any]] = {}
    for path in sorted(root.rglob("*.yaml")):
        for c in yaml.safe_load(path.read_text("utf-8")) or []:
            if isinstance(c, dict) and c.get("id"):
                c["_file"] = path.relative_to(root).as_posix()
                cases[c["id"]] = c
    # A parametrised test documented as one parent (TC-CMP-003) and as rows (TC-CMP-003.1 ...) counts once per row.
    parents = {cid.rsplit(".", 1)[0] for cid in cases if re.search(r"\.\d+$", cid)}
    return [c for cid, c in cases.items() if cid not in parents]


def _status(
    story_status: str, cases: list[Any], scripts: list[str], results: list[dict[str, Any]]
) -> str:
    if story_status != "done":
        return "Planned"
    if not cases and not scripts:
        return "Not covered"
    outcomes = [result_for(sc, results) for sc in scripts]
    if "Failed" in outcomes:
        return "Failing"
    if "Passed" in outcomes:
        return "Passing"
    return "Not run" if scripts else "Designed only"


def build(results: list[dict[str, Any]]) -> list[dict[str, Any]]:
    backlog = load_backlog()
    epics = {e["id"]: e["summary"] for e in backlog["epics"]}
    catalogue = load_catalogue()
    by_req: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for c in catalogue:
        for rid in c.get("requirements") or []:
            by_req[rid].append(c)
    by_story_marker: dict[str, list[str]] = defaultdict(list)
    for t in index_tests():
        for s in t["stories"]:
            by_story_marker[s].append(t["nodeid"])

    rows = []
    for s in backlog["stories"]:
        for n, ac in enumerate(s["acceptance"], start=1):
            rid = f"{s['id']}-AC{n}"
            cases = by_req.get(rid, [])
            scripts = sorted({c["script"] for c in cases if c.get("script")})
            if not scripts and n == 1:
                scripts = sorted(set(by_story_marker.get(s["id"], [])))
            status = _status(s["status"], cases, scripts, results)
            rows.append(
                {
                    "epic": s["epic"],
                    "epic_name": epics.get(s["epic"], ""),
                    "story": s["id"],
                    "sprint": s["sprint"],
                    "requirement": rid,
                    "criterion": ac,
                    "test_cases": len(cases),
                    "case_ids": " ".join(c["id"] for c in cases[:12])
                    + (" ..." if len(cases) > 12 else ""),
                    "scripts": len(scripts),
                    "script_list": " ".join(scripts[:5]),
                    "status": status,
                }
            )
    return rows


def write_csv(rows: list[dict[str, Any]], path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)


def summary(rows: list[dict[str, Any]]) -> dict[str, Any]:
    delivered = [r for r in rows if r["status"] != "Planned"]
    counts: dict[str, int] = defaultdict(int)
    for r in rows:
        counts[r["status"]] += 1
    covered = sum(
        1 for r in delivered if r["status"] in ("Passing", "Failing", "Not run", "Designed only")
    )
    passing = counts["Passing"]
    return {
        "requirements": len(rows),
        "delivered": len(delivered),
        "covered_pct": round(100 * covered / max(1, len(delivered))),
        "passing_pct": round(100 * passing / max(1, len(delivered))),
        "by_status": dict(counts),
    }
