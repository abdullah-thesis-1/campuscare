"""Agent 0 - Orchestrator: runs the eight agents in order with three human approval gates.

  python -m qa.pipeline US-CMP-001            # one story
  python -m qa.pipeline EP-CMP                # a whole epic
  python -m qa.pipeline EP-CMP --e2e          # include Playwright browser tests
  python -m qa.pipeline EP-CMP --jira         # create approved defects in Jira
  python -m qa.pipeline EP-CMP --llm          # let an LLM add questions and test cases (GITHUB_TOKEN)
  python -m qa.pipeline EP-CMP --auto-approve # CI mode: gates are approved and recorded as 'auto'

Gate 1: open questions   Gate 2: test cases   Gate 3: defect drafts
Every agent writes into qa/runs/<time>-<target>/ so the whole run can be audited and shown in a demo.
"""

from __future__ import annotations

import argparse
import os
import subprocess  # nosec
import sys
from datetime import datetime
from pathlib import Path
from typing import Any

import yaml

from qa.agents import (
    automation,
    defect,
    execution,
    failure_analysis,
    reporting,
    requirement,
    test_design,
    test_review,
)
from qa.common import TESTS, Run, approver

NAME = "orchestrator"


def open_file(path: Path) -> None:
    if sys.platform == "win32":
        os.startfile(path)  # type: ignore[attr-defined]  # noqa: S606  # nosec
    else:
        opener = "open" if sys.platform == "darwin" else "xdg-open"
        subprocess.run([opener, str(path)], check=False)  # noqa: S603  # nosec


def gate(r: Run, number: int, name: str, file: str, summary: str, warning: str = "") -> bool:
    """Ask a person to approve. Returns True when approved. Every decision is recorded."""
    print(f"\n=== Gate {number}: {name} ===\n{summary}\nReview: {r.path(file)}")
    if warning:
        print(f"Warning: {warning}")
    if r.auto_approve:
        decision = "approved (auto)"
    else:
        while True:
            answer = input("[a]pprove  [o]pen the file  [r]eject > ").strip().lower()
            if answer == "o":
                open_file(r.path(file))
                continue
            if answer in ("a", "r"):
                decision = "approved" if answer == "a" else "rejected"
                break
    record = {
        "gate": number,
        "name": name,
        "decision": decision,
        "by": "pipeline" if r.auto_approve else approver(),
        "at": datetime.now().isoformat(timespec="seconds"),
    }
    r.state.setdefault("gates", []).append(record)
    r.write("gates.json", r.state["gates"])
    r.log(NAME, f"gate {number} {decision}", gate=name)
    return decision.startswith("approved")


def defect_gate(r: Run) -> list[dict[str, Any]]:
    drafts = r.read("07_defects.json")
    if not drafts:
        gate(r, 3, "Defect drafts", "07_defects.md", "No product bugs found - nothing to approve.")
        return []
    listing = "\n".join(f"  {i}. [{d['severity']}] {d['title']}" for i, d in enumerate(drafts, 1))
    if r.auto_approve:
        gate(r, 3, "Defect drafts", "07_defects.md", f"{len(drafts)} drafts:\n{listing}")
        return drafts
    print(
        f"\n=== Gate 3: Defect drafts ===\n{len(drafts)} drafts:\n{listing}\nReview: {r.path('07_defects.md')}"
    )
    while True:
        answer = (
            input("Approve [a]ll, [n]one, numbers like 1,3, or [o]pen the file > ").strip().lower()
        )
        if answer == "o":
            open_file(r.path("07_defects.md"))
            continue
        parts = [p.strip() for p in answer.split(",") if p.strip()]
        if answer in ("a", "n") or (parts and all(p.isdigit() for p in parts)):
            break
    if answer == "a":
        chosen = drafts
    elif answer == "n":
        chosen = []
    else:
        picks = {int(p) for p in answer.split(",") if p.strip().isdigit()}
        chosen = [d for i, d in enumerate(drafts, 1) if i in picks]
    for d in drafts:
        d["status"] = "Approved" if d in chosen else "Rejected"
    r.write("07_defects.json", drafts)
    r.state.setdefault("gates", []).append(
        {
            "gate": 3,
            "name": "Defect drafts",
            "decision": f"approved {len(chosen)} of {len(drafts)}",
            "by": approver(),
            "at": datetime.now().isoformat(timespec="seconds"),
        }
    )
    r.write("gates.json", r.state["gates"])
    r.log(NAME, f"gate 3 approved {len(chosen)} of {len(drafts)}")
    return chosen


def save_catalogue(r: Run) -> Path:
    """Approved (Gate 2) cases become part of the documented test catalogue in tests/test_cases/ai/."""
    path = TESTS / "test_cases" / "ai" / f"{r.target.lower()}.yaml"
    path.parent.mkdir(parents=True, exist_ok=True)
    cases = [
        {k: v for k, v in c.items() if not k.startswith("_")} for c in r.read("02_test_cases.yaml")
    ]
    for c in cases:
        c["status"] = "Approved"
        c["approved_in"] = r.folder.name
    header = f"# {r.target}: test cases designed by the AI workflow and approved at Gate 2 ({r.folder.name}).\n"
    path.write_text(header + yaml.safe_dump(cases, sort_keys=False, allow_unicode=True), "utf-8")
    return path


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    p.add_argument("target", help="story ID (US-CMP-001) or epic ID (EP-CMP)")
    p.add_argument("--e2e", action="store_true", help="also run Playwright browser tests")
    p.add_argument("--jira", action="store_true", help="create approved defects in Jira")
    p.add_argument("--llm", action="store_true", help="use an LLM for extra questions and cases")
    p.add_argument("--auto-approve", action="store_true", help="approve gates automatically (CI)")
    p.add_argument("--junit", help="analyse an existing JUnit XML instead of running pytest")
    args = p.parse_args(argv)

    r = Run.create(args.target.upper(), llm=args.llm, auto_approve=args.auto_approve)
    print(f"CampusCare AI testing workflow - {r.target}\nRun folder: {r.folder}\n")
    r.log(NAME, "start", target=r.target, llm=args.llm, e2e=args.e2e, jira=args.jira)

    q = requirement.run(r)
    if not gate(r, 1, "Open questions", "01_open_questions.md",
                f"{q['requirements']} requirements, {q['questions']} open questions."):  # fmt: skip
        return 1

    d = test_design.run(r)
    rv = test_review.run(r)
    warn = (
        ""
        if rv["passed"]
        else f"review score {rv['score']} is below the pass mark - consider editing first"
    )
    if not gate(r, 2, "Test cases", "02_test_cases.yaml",
                f"{d['cases']} cases {d['techniques']}; review score {rv['score']}/100 (details in 03_review.md).",
                warn):  # fmt: skip
        return 1

    automation.run(r)
    saved = save_catalogue(r)
    r.log(NAME, "approved cases saved", summary=str(saved))
    execution.run(r, with_e2e=args.e2e, junit=args.junit)
    failure_analysis.run(r)
    defect.run(r)
    approved = defect_gate(r)
    if approved and args.jira:
        r.state["jira_bugs"] = defect.create_in_jira(r, approved)
    elif approved:
        r.log(NAME, "jira not requested", summary="add --jira to create approved bugs")

    m = reporting.run(r)
    r.log(NAME, "finished", pass_rate=m["pass_rate"])
    print(f"\nReport: {r.path('08_report.md')}\nRTM:    {r.path('08_rtm.csv')}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
