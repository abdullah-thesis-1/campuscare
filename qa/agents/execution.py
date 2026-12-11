"""Agent 5 - Execution agent.

Runs the module's automated tests with pytest (unit, API and, if asked, Playwright E2E), writes
JUnit XML and Allure results into the run folder, then re-runs only the failures once so the
failure-analysis agent can tell flaky tests from real failures.
"""

from __future__ import annotations

import shutil
import subprocess  # nosec
import sys
import xml.etree.ElementTree as ET  # nosec
from pathlib import Path
from typing import Any

from qa.common import MODULE_MARKERS, ROOT, Run

NAME = "execution-agent"


def nodeid(case: ET.Element) -> str:
    classname = case.get("classname", "")
    name = case.get("name", "")
    parts = classname.split(".")
    # tests.unit.test_x -> tests/unit/test_x.py ; tests.unit.test_x.TestClass -> ...::TestClass
    for i in range(len(parts), 0, -1):
        candidate = ROOT.joinpath(*parts[:i]).with_suffix(".py")
        if candidate.exists():
            rest = "::".join(parts[i:])
            path = "/".join(parts[:i]) + ".py"
            return f"{path}::{rest + '::' if rest else ''}{name}"
    return f"{classname}::{name}"


def parse_junit(path: Path) -> dict[str, Any]:
    root = ET.parse(path).getroot()  # noqa: S314  # nosec
    results = []
    for case in root.iter("testcase"):
        outcome, message, detail = "passed", "", ""
        for tag in ("failure", "error", "skipped"):
            el = case.find(tag)
            if el is not None:
                outcome = {"failure": "failed", "error": "error", "skipped": "skipped"}[tag]
                message = el.get("message", "")[:500]
                detail = (el.text or "")[-3000:]
                break
        results.append(
            {
                "nodeid": nodeid(case),
                "outcome": outcome,
                "time": float(case.get("time", 0) or 0),
                "message": message,
                "detail": detail,
            }
        )
    counts = {
        k: sum(1 for x in results if x["outcome"] == k)
        for k in ("passed", "failed", "error", "skipped")
    }
    return {"total": len(results), **counts, "results": results}


def pytest_cmd(args: list[str]) -> list[str]:
    return [sys.executable, "-m", "pytest", "-p", "no:cacheprovider", *args]


def run_pytest(args: list[str]) -> subprocess.CompletedProcess[str]:
    """Run pytest in the project root. Arguments come from this module, never from user text."""
    cmd = pytest_cmd(args)
    return subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True, check=False)  # noqa: S603  # nosec


def run(r: Run, *, with_e2e: bool = False, junit: str | None = None) -> dict[str, Any]:
    out = r.path("05_execution")
    out.mkdir(exist_ok=True)
    junit_path = out / "junit.xml"
    if junit:
        shutil.copy(junit, junit_path)
        r.log(NAME, "using existing results", file=junit)
    else:
        module = r.read("01_requirements.json")["requirements"][0]["module"]
        marker = MODULE_MARKERS.get(module, "smoke")
        expr = marker if with_e2e else f"{marker} and not e2e"
        args = [
            "-m",
            expr,
            f"--junitxml={junit_path}",
            f"--alluredir={out / 'allure-results'}",
            "-q",
        ]
        if not with_e2e:
            args += ["-n", "auto"]
        else:
            args += ["--browser", "chromium"]
        r.log(NAME, "running pytest", markers=expr)
        proc = run_pytest(args)
        (out / "pytest_output.txt").write_text(proc.stdout + proc.stderr, "utf-8")
    summary = parse_junit(junit_path)

    failed = [x["nodeid"] for x in summary["results"] if x["outcome"] in ("failed", "error")]
    flaky: list[str] = []
    if failed and not junit:
        rerun_xml = out / "rerun.xml"
        rerun_args = [*failed, f"--junitxml={rerun_xml}", "-q"]
        if with_e2e:
            rerun_args += ["--browser", "chromium"]
        proc = run_pytest(rerun_args)
        (out / "rerun_output.txt").write_text(proc.stdout + proc.stderr, "utf-8")
        if rerun_xml.exists():
            again = {x["nodeid"]: x["outcome"] for x in parse_junit(rerun_xml)["results"]}
            flaky = [n for n in failed if again.get(n) == "passed"]
    summary["flaky"] = flaky
    summary["pass_rate"] = round(
        100 * summary["passed"] / max(1, summary["total"] - summary["skipped"]), 1
    )
    r.write("05_execution/summary.json", summary)
    r.log(
        NAME,
        "done",
        summary=f"{summary['total']} run, {summary['passed']} passed, {summary['failed'] + summary['error']} failed, "
        f"{len(flaky)} flaky, pass rate {summary['pass_rate']}%",
    )
    return summary
