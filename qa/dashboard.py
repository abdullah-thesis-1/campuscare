"""Quality dashboard (deliverable 9): one HTML page built from real project data.

  python -m qa.dashboard --run-tests          # run pytest (unit/API/integration), then build
  python -m qa.dashboard --run-tests --e2e    # include Playwright browser tests
  python -m qa.dashboard --jira               # also pull Bugs from the Jira CC project
  python -m qa.dashboard                      # rebuild from the last results in reports/

Sources: reports/junit.xml (pytest), reports/coverage.xml (coverage.py), tests/test_cases/**
(documented test cases), planning/backlog.yaml (stories), qa/runs/*/08_metrics.json (AI workflow
runs and gate decisions) and Jira Bugs. Output: reports/dashboard.html and reports/rtm.csv.
"""

from __future__ import annotations

import argparse
import json
import sys
import xml.etree.ElementTree as ET  # nosec
from collections import Counter, defaultdict
from datetime import datetime
from html import escape
from pathlib import Path
from typing import Any

from qa import rtm
from qa.agents.automation import index_tests
from qa.agents.execution import parse_junit, run_pytest
from qa.agents.failure_analysis import classify, short_error
from qa.common import ROOT, RUNS, load_backlog

REPORTS = ROOT / "reports"
TARGET_CASES = 570
MODULE_ORDER = [
    ("accessibility", "Accessibility"),
    ("security", "Security"),
    ("ai", "AI"),
    ("complaints", "Complaints"),
    ("auth", "Accounts"),
    ("notifications", "Notifications"),
    ("rbac", "Access control"),
]


# ---------------------------------------------------------------- data


def module_of(nodeid: str, markers: dict[str, list[str]]) -> str:
    marks = markers.get(nodeid.split("[")[0], [])
    for key, label in MODULE_ORDER:
        if key in marks:
            return label
    if "test_qa_" in nodeid:
        return "AI workflow"
    if "e2e" in nodeid:
        return "Browser (E2E)"
    return "Other"


def coverage(path: Path) -> dict[str, Any]:
    if not path.exists():
        return {"total": None, "apps": {}}
    root = ET.parse(path).getroot()  # noqa: S314  # nosec
    apps: dict[str, list[float]] = defaultdict(lambda: [0.0, 0.0])
    for cls in root.iter("class"):
        parts = cls.get("filename", "").replace("\\", "/").split("/")
        app = parts[1] if len(parts) > 2 and parts[0] == "apps" else parts[0]
        lines = cls.findall("lines/line")
        apps[app][0] += sum(1 for ln in lines if int(ln.get("hits", "0")) > 0)
        apps[app][1] += len(lines)
    return {
        "total": round(100 * float(root.get("line-rate", 0)), 1),
        "apps": {a: round(100 * c / t, 1) for a, (c, t) in sorted(apps.items()) if t},
    }


def nfr_results() -> list[list[str]]:
    """Rows for the non-functional card from files the NFR commands write into reports/."""
    import csv as _csv

    rows: list[list[str]] = []
    perf = REPORTS / "perf_stats.csv"
    if perf.exists():
        agg = next(
            (
                r
                for r in _csv.DictReader(perf.open(encoding="utf-8"))
                if r.get("Name") == "Aggregated"
            ),
            None,
        )
        if agg and agg.get("95%", "N/A").isdigit():
            reqs, fails = int(agg["Request Count"]), int(agg["Failure Count"])
            rows.append(
                [
                    "Performance (Locust)",
                    f"{reqs} requests, {float(agg['Requests/s']):.1f} req/s, median {agg['50%']} ms, "
                    f"p95 {agg['95%']} ms, failures {fails}",
                    "PASS" if int(agg["95%"]) <= 800 and fails <= reqs * 0.01 else "FAIL",
                ]
            )
    cross = REPORTS / "crossbrowser.xml"
    if cross.exists():
        c = parse_junit(cross)
        by_browser: Counter[str] = Counter()
        for r in c["results"]:
            if r["outcome"] == "passed":
                by_browser[r["nodeid"].rsplit("[", 1)[-1].rstrip("]")] += 1
        detail = ", ".join(f"{b} {n}" for b, n in sorted(by_browser.items()))
        rows.append(
            [
                "Cross-browser (Playwright)",
                f"{c['passed']}/{c['total']} passed ({detail})",
                "PASS" if c["passed"] == c["total"] - c["skipped"] else "FAIL",
            ]
        )
    fuzz = REPORTS / "fuzz.txt"
    if fuzz.exists():
        tail = [
            ln.strip()
            for ln in fuzz.read_text("utf-8", errors="replace").splitlines()
            if ln.strip()
        ][-1:]
        text = tail[0][:160] if tail else "no output"
        rows.append(
            [
                "API fuzzing (schemathesis)",
                text,
                "PASS" if "fail" not in text.lower() and "error" not in text.lower() else "CHECK",
            ]
        )
    return rows


def agent_runs() -> list[dict[str, Any]]:
    out = []
    for f in sorted(RUNS.glob("*/08_metrics.json"), reverse=True):
        try:
            out.append(json.loads(f.read_text("utf-8")))
        except json.JSONDecodeError:
            continue
    return out


def jira_bugs() -> list[dict[str, Any]]:
    from qa.jira import Jira, JiraError

    try:
        j = Jira()
        data = j.call(
            "POST",
            "/rest/api/3/search/jql",
            json={
                "jql": f'project = "{j.project}" AND issuetype = Bug ORDER BY created DESC',
                "fields": ["summary", "status", "priority", "labels", "created"],
                "maxResults": 100,
            },
        )
    except JiraError as err:
        print(f"Jira skipped: {err}")
        return []
    return [
        {
            "key": i["key"],
            "summary": i["fields"]["summary"],
            "status": i["fields"]["status"]["name"],
            "category": i["fields"]["status"]["statusCategory"]["key"],
            "priority": (i["fields"].get("priority") or {}).get("name", ""),
            "labels": i["fields"].get("labels", []),
            "url": j.browse(i["key"]),
        }
        for i in data.get("issues", [])
    ]


def local_defects() -> list[dict[str, Any]]:
    out = []
    for f in sorted(RUNS.glob("*/07_defects.json"), reverse=True):
        for d in json.loads(f.read_text("utf-8")):
            out.append(
                {
                    "key": d["id"],
                    "summary": d["title"],
                    "status": d.get("status", "Draft"),
                    "category": "new",
                    "priority": d.get("priority", ""),
                    "labels": [d["severity"]],
                    "url": "",
                }
            )
    return out


def collect(args: argparse.Namespace) -> dict[str, Any]:
    junit, cov = REPORTS / "junit.xml", REPORTS / "coverage.xml"
    if args.run_tests:
        REPORTS.mkdir(exist_ok=True)
        marker = "not slow" if args.e2e else "not e2e"
        extra = ["--browser", "chromium"] if args.e2e else []
        print(f"Running pytest -m '{marker}' ...")
        proc = run_pytest(
            [
                "-m",
                marker,
                "-n",
                "auto",
                f"--junitxml={junit}",
                "--cov=src",
                f"--cov-report=xml:{cov}",
                "-q",
                *extra,
            ]
        )
        print(proc.stdout.strip().splitlines()[-1] if proc.stdout.strip() else proc.stderr[-500:])
        from qa import catalogue

        catalogue.main()  # keep tests/test_cases/automated.yaml in step with the suite
    tests = (
        parse_junit(junit)
        if junit.exists()
        else {"total": 0, "passed": 0, "failed": 0, "error": 0, "skipped": 0, "results": []}
    )
    markers = {t["nodeid"]: t["markers"] for t in index_tests()}
    by_module: dict[str, Counter[str]] = defaultdict(Counter)
    for r in tests["results"]:
        by_module[module_of(r["nodeid"], markers)][r["outcome"]] += 1
    failures = []
    for r in tests["results"]:
        if r["outcome"] in ("failed", "error"):
            cat, advice = classify(r, set())
            failures.append(
                {"nodeid": r["nodeid"], "category": cat, "error": short_error(r), "advice": advice}
            )
    catalogue = rtm.load_catalogue()
    rows = rtm.build(tests["results"])
    if rows:
        rtm.write_csv(rows, REPORTS / "rtm.csv")
    backlog = load_backlog()
    bugs = jira_bugs() if args.jira else local_defects()
    executed = tests["total"] - tests["skipped"]
    return {
        "generated": datetime.now().strftime("%d %b %Y %H:%M"),
        "tests": tests,
        "pass_rate": round(100 * tests["passed"] / max(1, executed), 1),
        "by_module": {k: dict(v) for k, v in sorted(by_module.items())},
        "failures": failures,
        "coverage": coverage(cov),
        "catalogue": catalogue,
        "techniques": Counter(c.get("technique", "?") for c in catalogue),
        "types": Counter(c.get("type", "Functional") for c in catalogue),
        "rtm_rows": rows,
        "rtm": rtm.summary(rows),
        "backlog": backlog,
        "runs": agent_runs(),
        "nfr": nfr_results(),
        "bugs": bugs,
        "bug_source": "Jira" if args.jira else "agent drafts (add --jira for live Jira data)",
    }


# ---------------------------------------------------------------- html

CSS = """
*{box-sizing:border-box}body{margin:0;font-family:Inter,system-ui,Segoe UI,sans-serif;background:#F5F7FA;color:#334155}
header{background:#0F1B2D;color:#fff;padding:24px 40px}header h1{margin:0;font-size:26px}header p{margin:6px 0 0;color:#CBD5E1}
main{max-width:1280px;margin:0 auto;padding:28px 40px}h2{font-size:18px;color:#0F1B2D;margin:0 0 14px}
.grid{display:grid;gap:16px}.k6{grid-template-columns:repeat(auto-fit,minmax(180px,1fr))}.two{grid-template-columns:repeat(auto-fit,minmax(420px,1fr))}
.card{background:#fff;border:1px solid #E2E8F0;border-radius:14px;padding:20px;margin-bottom:16px}
.kpi .l{font-size:13px;color:#5B6577;margin:0}.kpi .v{font-size:30px;font-weight:800;color:#0F1B2D;margin:6px 0 2px}.kpi .s{font-size:12px;color:#5B6577;margin:0}
.ok{color:#0B6E5F}.warn{color:#B45309}.bad{color:#B42318}
.bar{display:flex;height:12px;border-radius:99px;overflow:hidden;background:#E2E8F0}.bar span{display:block;height:100%}
.row{display:grid;grid-template-columns:160px 1fr 90px;gap:12px;align-items:center;font-size:14px;margin:8px 0}
table{width:100%;border-collapse:collapse;font-size:13px}th{text-align:left;color:#5B6577;font-weight:600;padding:8px;border-bottom:1px solid #E2E8F0;background:#FAFBFC}
td{padding:8px;border-bottom:1px solid #EEF2F6;vertical-align:top}.mono{font-family:Consolas,monospace;font-size:12px}
.b{display:inline-block;padding:2px 8px;border-radius:99px;font-size:12px;font-weight:600}
.legend{display:flex;gap:14px;font-size:12px;margin-top:8px}.legend i{display:inline-block;width:10px;height:10px;border-radius:3px;margin-right:4px}
footer{color:#5B6577;font-size:12px;padding:0 40px 30px;max-width:1280px;margin:0 auto}
"""


def pct_class(v: float | None, good: float, warn: float) -> str:
    if v is None:
        return ""
    return "ok" if v >= good else ("warn" if v >= warn else "bad")


BADGE = {
    "green": ("#E6F2EF", "#065F46", {"Passing", "Passed", "done", "Done"}),
    "red": ("#FDECEA", "#8A1C12", {"Failing", "PRODUCT_BUG", "Failed"}),
    "amber": (
        "#FEF3E2",
        "#92400E",
        {"Not covered", "UNKNOWN", "LOCATOR_OR_TIMING", "FLAKY", "Not run"},
    ),
    "purple": ("#F1EBFD", "#5B21B6", {"TEST_CODE", "ENVIRONMENT", "Designed only"}),
}


def badge(text: str, key: str = "") -> str:
    bg, fg = "#E8EFFD", "#1E40AF"
    for b, f, names in BADGE.values():
        if text in names or key in names:
            bg, fg = b, f
    return f"<span class='b' style='background:{bg};color:{fg}'>{escape(text)}</span>"


def kpi(label: str, value: str, sub: str = "", cls: str = "") -> str:
    return f'<div class="card kpi"><p class="l">{escape(label)}</p><p class="v {cls}">{escape(value)}</p><p class="s">{escape(sub)}</p></div>'


def stacked(parts: list[tuple[float, str]]) -> str:
    total = sum(p for p, _ in parts) or 1
    return (
        '<div class="bar">'
        + "".join(
            f'<span style="width:{100 * p / total:.1f}%;background:{c}"></span>'
            for p, c in parts
            if p
        )
        + "</div>"
    )


def table(headers: list[str], rows: list[list[str]]) -> str:
    head = "".join(f"<th>{escape(h)}</th>" for h in headers)
    body = "".join("<tr>" + "".join(f"<td>{c}</td>" for c in r) + "</tr>" for r in rows)
    return f"<table><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table>"


def _nfr_section(d: dict[str, Any]) -> list[str]:
    sec = d["by_module"].get("Security", {})
    acc = d["by_module"].get("Accessibility", {})
    rows = [
        [
            "Security (OWASP tests)",
            f"{sec.get('passed', 0)} passed, {sec.get('failed', 0) + sec.get('error', 0)} failed",
            "PASS" if sec and not sec.get("failed") and not sec.get("error") else "n/a",
        ],
        [
            "Accessibility (axe-core)",
            f"{acc.get('passed', 0)} passed, {acc.get('failed', 0) + acc.get('error', 0)} failed",
            "PASS" if acc and not acc.get("failed") and not acc.get("error") else "n/a",
        ],
        *d["nfr"],
    ]
    shown = [
        [
            escape(a),
            escape(b),
            badge(c, "Passed" if c == "PASS" else ("Failed" if c == "FAIL" else "")),
        ]
        for a, b, c in rows
    ]
    return [
        '<div class="card"><h2>Non-functional testing</h2>',
        table(["Area", "Result", "Gate"], shown),
        "<p class='s'>Performance, cross-browser and fuzz rows appear after running the commands in docs/non-functional-testing.md.</p></div>",
    ]


def _evidence_sections(d: dict[str, Any]) -> list[str]:
    out: list[str] = []
    out.append('<div class="card"><h2>Failures (classified by the failure-analysis agent)</h2>')
    if d["failures"]:
        out.append(
            table(
                ["Test", "Category", "Error", "Advice"],
                [
                    [
                        f"<span class='mono'>{escape(f['nodeid'])}</span>",
                        badge(f["category"]),
                        escape(f["error"]),
                        escape(f["advice"]),
                    ]
                    for f in d["failures"]
                ],
            )
        )
    else:
        out.append("<p>No failures in the latest run.</p>")
    out.append("</div>")

    out.append(f'<div class="card"><h2>Defects ({escape(d["bug_source"])})</h2>')
    if d["bugs"]:
        out.append(
            table(
                ["Key", "Summary", "Priority", "Status", "Labels"],
                [
                    [
                        f"<a href='{escape(b['url'])}'>{escape(b['key'])}</a>"
                        if b["url"]
                        else escape(b["key"]),
                        escape(b["summary"]),
                        escape(b["priority"]),
                        badge(b["status"], b["category"]),
                        escape(", ".join(b["labels"])),
                    ]
                    for b in d["bugs"]
                ],
            )
        )
    else:
        out.append("<p>No defects recorded.</p>")
    out.append("</div>")

    out.append('<div class="card"><h2>AI testing workflow runs</h2>')
    if d["runs"]:
        out.append(
            table(
                [
                    "Run",
                    "Target",
                    "Cases",
                    "Review",
                    "Automated",
                    "Pass rate",
                    "Failures",
                    "Defects",
                    "Gates",
                ],
                [
                    [
                        f"<span class='mono'>{escape(r['run'])}</span>",
                        escape(r["target"]),
                        str(r["test_cases"]),
                        f"{r['review_score']}/100",
                        f"{r['automation_coverage']}%",
                        f"{r['pass_rate']}%",
                        escape(json.dumps(r["failures_by_category"])),
                        f"{r['defects_drafted']} drafted / {r['defects_created']} in Jira",
                        escape("; ".join(f"G{g['gate']} {g['decision']}" for g in r["gates"])),
                    ]
                    for r in d["runs"][:15]
                ],
            )
        )
    else:
        out.append("<p>No runs yet. Try: python -m qa.pipeline EP-CMP</p>")
    out.append("</div>")
    return out


def render(d: dict[str, Any]) -> str:
    t, cov, rs = d["tests"], d["coverage"], d["rtm"]
    open_bugs = [b for b in d["bugs"] if b["category"] != "done"]
    stories = d["backlog"]["stories"]
    done_pts = sum(s["points"] for s in stories if s["status"] == "done")
    all_pts = sum(s["points"] for s in stories)
    n_cases = len(d["catalogue"])
    out = [
        f"<!doctype html><html lang='en'><head><meta charset='utf-8'><title>CampusCare quality dashboard</title><style>{CSS}</style></head><body>"
    ]
    out.append(
        f"<header><h1>CampusCare quality dashboard</h1><p>Generated {escape(d['generated'])} from pytest, coverage, test catalogues, the AI workflow runs and {escape(d['bug_source'])}.</p></header><main>"
    )

    out.append('<div class="grid k6">')
    out.append(
        kpi(
            "Pass rate",
            f"{d['pass_rate']}%",
            f"{t['passed']} of {t['total'] - t['skipped']} executed",
            pct_class(d["pass_rate"], 95, 85),
        )
    )
    out.append(
        kpi(
            "Tests executed",
            str(t["total"]),
            f"{t['failed'] + t['error']} failed, {t['skipped']} skipped",
        )
    )
    out.append(
        kpi(
            "Code coverage",
            f"{cov['total']}%" if cov["total"] is not None else "n/a",
            "gate: 80%",
            pct_class(cov["total"], 80, 70),
        )
    )
    out.append(
        kpi(
            "Documented test cases",
            str(n_cases),
            f"target {TARGET_CASES}",
            pct_class(100 * n_cases / TARGET_CASES, 100, 60),
        )
    )
    out.append(
        kpi(
            "Requirements passing",
            f"{rs['passing_pct']}%",
            f"{rs['delivered']} delivered criteria, {rs['covered_pct']}% covered",
            pct_class(rs["passing_pct"], 90, 70),
        )
    )
    out.append(
        kpi(
            "Open defects",
            str(len(open_bugs)),
            f"{len(d['bugs'])} logged in total",
            "ok" if not open_bugs else "warn",
        )
    )
    out.append("</div>")

    out.append('<div class="grid two"><div class="card"><h2>Tests by module</h2>')
    for mod, c in d["by_module"].items():
        p, f, s = c.get("passed", 0), c.get("failed", 0) + c.get("error", 0), c.get("skipped", 0)
        out.append(
            f'<div class="row"><span>{escape(mod)}</span>{stacked([(p, "#0B6E5F"), (f, "#B42318"), (s, "#94A3B8")])}<span>{p}/{p + f + s}</span></div>'
        )
    out.append(
        '<div class="legend"><span><i style="background:#0B6E5F"></i>passed</span><span><i style="background:#B42318"></i>failed</span><span><i style="background:#94A3B8"></i>skipped</span></div></div>'
    )

    out.append('<div class="card"><h2>Code coverage by app</h2>')
    for app, v in cov["apps"].items():
        color = "#0B6E5F" if v >= 80 else ("#B45309" if v >= 70 else "#B42318")
        out.append(
            f'<div class="row"><span>{escape(app)}</span>{stacked([(v, color), (100 - v, "#E2E8F0")])}<span>{v}%</span></div>'
        )
    if not cov["apps"]:
        out.append("<p>No coverage.xml yet. Run with --run-tests.</p>")
    out.append("</div></div>")

    out.append('<div class="grid two"><div class="card"><h2>Test cases by technique</h2>')
    for tech, n in d["techniques"].most_common():
        out.append(
            f'<div class="row"><span>{escape(str(tech))}</span>{stacked([(n, "#1D4ED8"), (max(d["techniques"].values()) - n, "#E2E8F0")])}<span>{n}</span></div>'
        )
    out.append('</div><div class="card"><h2>Backlog progress</h2>')
    for sprint in sorted({s["sprint"] for s in stories}):
        ss = [s for s in stories if s["sprint"] == sprint]
        dp = sum(s["points"] for s in ss if s["status"] == "done")
        tp = sum(s["points"] for s in ss)
        out.append(
            f'<div class="row"><span>Sprint {sprint}</span>{stacked([(dp, "#0B6E5F"), (tp - dp, "#E2E8F0")])}<span>{dp}/{tp} pts</span></div>'
        )
    out.append(f"<p class='s'>{done_pts} of {all_pts} story points delivered.</p></div></div>")

    out += _nfr_section(d)
    out += _evidence_sections(d)

    out.append(
        f'<div class="card"><h2>Requirements traceability (summary per story)</h2><p class="s">Full matrix: reports/rtm.csv ({len(d["rtm_rows"])} rows). Status counts: {escape(json.dumps(rs["by_status"]))}</p>'
    )
    per_story: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for r in d["rtm_rows"]:
        per_story[r["story"]].append(r)
    rows = []
    for sid, rr in per_story.items():
        statuses = Counter(r["status"] for r in rr)
        worst = next(
            (
                s
                for s in (
                    "Failing",
                    "Not covered",
                    "Not run",
                    "Designed only",
                    "Passing",
                    "Planned",
                )
                if statuses.get(s)
            ),
            "Planned",
        )
        rows.append(
            [
                escape(sid),
                escape(rr[0]["epic_name"]),
                str(rr[0]["sprint"]),
                str(len(rr)),
                str(sum(r["test_cases"] for r in rr)),
                str(sum(r["scripts"] for r in rr)),
                badge(worst),
            ]
        )
    out.append(
        table(["Story", "Epic", "Sprint", "Criteria", "Test cases", "Scripts", "Status"], rows)
    )
    out.append(
        "</div></main><footer>Built by qa/dashboard.py. Every number comes from files in the repository or the Jira API.</footer></body></html>"
    )
    return "\n".join(out)


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    p.add_argument(
        "--run-tests", action="store_true", help="run pytest first and save junit + coverage"
    )
    p.add_argument("--e2e", action="store_true", help="include Playwright tests when running")
    p.add_argument("--jira", action="store_true", help="read Bugs from Jira")
    p.add_argument("--out", default=str(REPORTS / "dashboard.html"))
    args = p.parse_args(argv)
    data = collect(args)
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(render(data), "utf-8")
    (out.parent / "dashboard.json").write_text(
        json.dumps(
            {
                "generated": data["generated"],
                "pass_rate": data["pass_rate"],
                "tests": {k: v for k, v in data["tests"].items() if k != "results"},
                "coverage": data["coverage"]["total"],
                "documented_cases": len(data["catalogue"]),
                "rtm": data["rtm"],
                "open_defects": sum(1 for b in data["bugs"] if b["category"] != "done"),
            },
            indent=2,
        ),
        "utf-8",
    )
    print(f"Dashboard: {out}\nRTM:       {REPORTS / 'rtm.csv'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
