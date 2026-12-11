"""The AI testing workflow itself is tested: each agent's rules and one full pipeline run."""

import json

import allure
import pytest
import yaml
from qa import common, pipeline
from qa.agents import (
    automation,
    defect,
    execution,
    failure_analysis,
    requirement,
    test_design,
    test_review,
)

pytestmark = [pytest.mark.unit, allure.epic("Quality engineering"), allure.feature("AI agents")]

JUNIT = """<?xml version="1.0" encoding="utf-8"?>
<testsuites><testsuite name="pytest">
<testcase classname="tests.unit.test_sla" name="test_critical_counts_round_the_clock" time="0.1"/>
<testcase classname="tests.unit.test_complaint_transitions" name="test_reopen_then_work_again" time="0.1">
<failure message="AssertionError: assert 'RESOLVED' == 'IN_PROGRESS'">E   AssertionError: assert 'RESOLVED' == 'IN_PROGRESS'</failure></testcase>
<testcase classname="tests.e2e.specs.test_complaints" name="test_full_complaint_lifecycle[chromium]" time="3">
<failure message="TimeoutError">TimeoutError: Timeout 5000ms exceeded. waiting for get_by_test_id("x")</failure></testcase>
</testsuite></testsuites>
"""


def _req(text, rid="US-CMP-001-AC1"):
    return {"id": rid, "story": "US-CMP-001", "module": "CMP", "priority": "High", "text": text}


@pytest.mark.tc("TC-QA-001")
def test_requirement_agent_flags_vague_and_untestable_text():
    story = {"id": "US-X-001", "acceptance": []}
    assert requirement.questions_for(story, "R1", "The page loads fast and is user-friendly")
    assert requirement.questions_for(story, "R2", "Shows the list of items")
    assert requirement.questions_for(story, "R3", "Title must be 10-100 characters") == []


@pytest.mark.tc("TC-QA-002")
def test_requirement_agent_selects_story_or_epic():
    assert len(requirement.select_stories("US-CMP-001")) == 1
    assert len(requirement.select_stories("EP-CMP")) > 5
    with pytest.raises(SystemExit):
        requirement.select_stories("US-NOPE-999")


@pytest.mark.tc("TC-QA-003")
def test_design_agent_creates_four_boundaries_for_a_range():
    d = test_design.Designer("CMP")
    test_design.design_for(d, _req("Title 10-100 characters"))
    bva = [c for c in d.cases if c["technique"] == "BVA"]
    assert [c["title"].split(" bva ")[1].split()[0] for c in bva] == ["9", "10", "100", "101"]
    assert [c["polarity"] for c in bva] == ["Negative", "Edge", "Edge", "Negative"]


@pytest.mark.tc("TC-QA-004")
@pytest.mark.parametrize(
    ("text", "technique"),
    [
        ("At most 5 open complaints per student", "BVA"),
        ("Reopen within 7 days of resolution", "BVA"),
        ("Only the assignee can move the work", "DT"),
        ("Any move not in the workflow table returns 409 INVALID_TRANSITION", "ST"),
    ],
)
def test_design_agent_picks_the_right_technique(text, technique):
    d = test_design.Designer("CMP")
    test_design.design_for(d, _req(text))
    assert technique in {c["technique"] for c in d.cases}
    assert all(c["id"].startswith("TC-CMP-AI-") for c in d.cases)


@pytest.mark.tc("TC-QA-005")
def test_review_agent_scores_and_finds_gaps():
    reqs = [_req("Title 10-100 characters"), _req("Shows a list", "US-CMP-001-AC2")]
    d = test_design.Designer("CMP")
    test_design.design_for(d, reqs[0])
    good = test_review.review(reqs[:1], d.cases)
    assert good["passed"]
    assert good["coverage"] == 100
    bad = test_review.review(reqs, [*d.cases, dict(d.cases[0])])
    rules = {f["rule"] for f in bad["findings"]}
    assert {"coverage", "unique-id", "duplicate"} <= rules
    assert bad["score"] < good["score"]


@pytest.mark.tc("TC-QA-006")
def test_automation_agent_indexes_and_matches_existing_tests():
    index = automation.index_tests()
    assert any("TC-CMP-001" in t["tc"] for t in index)
    case = {"module": "CMP", "story": "US-CMP-001", "technique": "BVA",
            "title": "Title length bva 9 characters (allowed 10-100)", "expected_results": ["Rejected"]}  # fmt: skip
    match, score = automation.best_match(case, index)
    assert match["nodeid"].endswith("test_title_length_bva")
    assert score >= automation.MATCH_THRESHOLD


@pytest.mark.tc("TC-QA-007")
def test_automation_agent_generates_valid_python():
    d = test_design.Designer("CMP")
    test_design.design_for(d, _req("Comments 2-1000 characters"))
    code = automation.skeleton("US-CMP-007", "CMP", d.cases)
    compile(code, "generated.py", "exec")
    assert code.count("pytest.skip(") == len(d.cases)


@pytest.mark.tc("TC-QA-008")
def test_execution_agent_parses_junit(tmp_path):
    f = tmp_path / "junit.xml"
    f.write_text(JUNIT, "utf-8")
    s = execution.parse_junit(f)
    assert (s["total"], s["passed"], s["failed"]) == (3, 1, 2)
    assert (
        s["results"][0]["nodeid"] == "tests/unit/test_sla.py::test_critical_counts_round_the_clock"
    )


@pytest.mark.tc("TC-QA-009")
@pytest.mark.parametrize(
    ("message", "category"),
    [
        ("AssertionError: assert 1 == 2", "PRODUCT_BUG"),
        ("TimeoutError: Timeout 5000ms exceeded", "LOCATOR_OR_TIMING"),
        ("ModuleNotFoundError: No module named 'x'", "TEST_CODE"),
        ("psycopg.OperationalError: could not connect to server", "ENVIRONMENT"),
        ("Something odd happened", "UNKNOWN"),
    ],
)
def test_failure_analysis_classifies(message, category):
    failure = {"nodeid": "t::x", "message": message, "detail": ""}
    assert failure_analysis.classify(failure, set())[0] == category


@pytest.mark.tc("TC-QA-010")
def test_flaky_beats_every_other_category():
    failure = {"nodeid": "t::x", "message": "AssertionError", "detail": ""}
    assert failure_analysis.classify(failure, {"t::x"})[0] == "FLAKY"


@pytest.mark.tc("TC-QA-011")
@pytest.mark.parametrize(
    ("markers", "sev"),
    [(["security"], "S1"), (["p1"], "S2"), (["smoke"], "S2"), ([], "S3"), (["p3"], "S4")],
)
def test_defect_severity(markers, sev):
    assert defect.severity(markers) == sev


@allure.title("TC-QA-012: Full pipeline run with three gates on recorded results")
@pytest.mark.tc("TC-QA-012")
@pytest.mark.p1
def test_full_pipeline_run(tmp_path, monkeypatch):
    monkeypatch.setattr(common, "RUNS", tmp_path / "runs")
    monkeypatch.setattr(pipeline, "TESTS", tmp_path / "tests")
    junit = tmp_path / "junit.xml"
    junit.write_text(JUNIT, "utf-8")
    assert pipeline.main(["US-CMP-005", "--auto-approve", "--junit", str(junit)]) == 0
    run_dir = next((tmp_path / "runs").iterdir())
    metrics = json.loads((run_dir / "08_metrics.json").read_text("utf-8"))
    assert [g["gate"] for g in metrics["gates"]] == [1, 2, 3]
    assert metrics["failures_by_category"] == {"PRODUCT_BUG": 1, "LOCATOR_OR_TIMING": 1}
    assert metrics["defects_drafted"] == 1
    for name in (
        "01_open_questions.md",
        "02_test_cases.yaml",
        "03_review.md",
        "08_rtm.csv",
        "08_report.md",
    ):
        assert (run_dir / name).exists()
    saved_file = tmp_path / "tests" / "test_cases" / "ai" / "us-cmp-005.yaml"
    saved = yaml.safe_load(saved_file.read_text("utf-8"))
    assert all(c["status"] == "Approved" for c in saved)
    assert saved[0]["id"] == "TC-CMP-AI-005-01"


@pytest.mark.tc("TC-QA-013")
def test_gate_rejection_stops_the_pipeline(tmp_path, monkeypatch):
    monkeypatch.setattr(common, "RUNS", tmp_path / "runs")
    monkeypatch.setattr(pipeline, "TESTS", tmp_path / "tests")
    monkeypatch.setattr("builtins.input", lambda _prompt: "r")
    assert pipeline.main(["US-CMP-005"]) == 1
    run_dir = next((tmp_path / "runs").iterdir())
    gates = json.loads((run_dir / "gates.json").read_text("utf-8"))
    assert gates[0]["decision"] == "rejected"
    assert not (run_dir / "02_test_cases.yaml").exists()


@pytest.mark.tc("TC-QA-014")
def test_case_ids_are_stable_per_story():
    d = test_design.Designer("CMP")
    test_design.design_for(
        d, {**_req("Only the assignee can move the work", "US-CMP-005-AC1"), "story": "US-CMP-005"}
    )
    test_design.design_for(d, {**_req("Title 10-100 characters"), "story": "US-CMP-001"})
    ids = [c["id"] for c in d.cases]
    assert ids[0] == "TC-CMP-AI-005-01"
    assert any(i.startswith("TC-CMP-AI-001-") for i in ids)
    assert len(ids) == len(set(ids))


@pytest.mark.tc("TC-QA-015")
def test_rtm_and_dashboard_build(tmp_path, monkeypatch):
    from qa import dashboard, rtm

    rows = rtm.build([])
    assert rows
    assert {"requirement", "story", "status"} <= set(rows[0])
    assert {r["status"] for r in rows if r["story"].startswith("US-APT")} == {"Planned"}
    monkeypatch.setattr(dashboard, "REPORTS", tmp_path)
    monkeypatch.setattr(dashboard, "RUNS", tmp_path / "runs")
    junit = tmp_path / "junit.xml"
    junit.write_text(JUNIT, "utf-8")
    assert dashboard.main(["--out", str(tmp_path / "dashboard.html")]) == 0
    html = (tmp_path / "dashboard.html").read_text("utf-8")
    assert "CampusCare quality dashboard" in html
    assert "PRODUCT_BUG" in html
    assert (tmp_path / "rtm.csv").exists()


@pytest.mark.tc("TC-QA-016")
def test_catalogue_expands_parametrised_tests(tmp_path, monkeypatch):
    from qa import catalogue, rtm

    nodeids = [
        "tests/unit/test_complaint_services.py::test_title_length_bva[9-False]",
        "tests/unit/test_complaint_services.py::test_title_length_bva[10-True]",
        "tests/unit/test_complaint_services.py::test_submit_creates_complaint",
        "tests/e2e/specs/test_complaints.py::test_full_complaint_lifecycle[chromium]",
    ]
    cases = catalogue.build(nodeids)
    ids = [c["id"] for c in cases]
    assert ids == ["TC-CMP-003.1", "TC-CMP-003.2", "TC-CMP-001", "TC-CE2E-001"]
    assert cases[0]["technique"] == "BVA"
    assert cases[3]["level"] == "E2E"
    assert cases[3]["technique"] == "UC"
    (tmp_path / "a.yaml").write_text(
        yaml.safe_dump([{"id": "TC-CMP-003", "title": "parent"}]), "utf-8"
    )
    (tmp_path / "b.yaml").write_text(yaml.safe_dump(cases), "utf-8")
    loaded = {c["id"] for c in rtm.load_catalogue(tmp_path)}
    assert "TC-CMP-003" not in loaded
    assert {"TC-CMP-003.1", "TC-CMP-003.2"} <= loaded
