"""Agent 2 - Test design agent.

Turns each requirement into test cases using the techniques from the constitution:
boundary value analysis (BVA) for ranges and limits, equivalence partitioning (EP) for valid and
invalid classes, state transition (ST) for workflow rules, decision table (DT) for role rules and
use cases (UC) for the main flow. Output is a catalogue in the same format as tests/test_cases.
"""

from __future__ import annotations

import re
from typing import Any

from qa import llm
from qa.common import Run

NAME = "test-design-agent"

RANGE = re.compile(r"([A-Za-z][A-Za-z ]{0,30}?)?\s*(\d+)\s*(?:-|–|to)\s*(\d+)\s*([a-zA-Z%]*)")
LIMIT = re.compile(r"\b(?:at most|max(?:imum)?|up to|no more than)\s+(\d+)\s*([a-zA-Z ]*)", re.I)
WITHIN = re.compile(r"\bwithin\s+(\d+)\s*(hours?|days?|minutes?)", re.I)
ROLE = re.compile(r"\b(only|cannot|can't|never|not allowed|other)\b", re.I)
STATE = re.compile(
    r"\b(status|transition|workflow|reopen|resolve|assign|withdraw|close|hold|state)\b", re.I
)
CODE = re.compile(r"\b(4\d\d)\b|\b([A-Z]{3,}_[A-Z_]+)\b")
PRIORITY = {"Highest": "P1", "High": "P1", "Medium": "P2", "Low": "P3", "Lowest": "P3"}


class Designer:
    def __init__(self, module: str) -> None:
        self.module = module
        self.counters: dict[str, int] = {}
        self.cases: list[dict[str, Any]] = []

    def add(self, req: dict[str, Any], title: str, technique: str, polarity: str,
            steps: list[str], expected: list[str], source: str = "rules") -> None:  # fmt: skip
        # IDs are stable per story (TC-CMP-AI-005-03), so a story run and an epic run agree.
        story_no = req["story"].split("-")[-1]
        n = self.counters[req["story"]] = self.counters.get(req["story"], 0) + 1
        self.cases.append(
            {
                "id": f"TC-{self.module}-AI-{story_no}-{n:02d}",
                "title": title,
                "module": self.module,
                "story": req["story"],
                "requirements": [req["id"]],
                "type": "Functional",
                "technique": technique,
                "polarity": polarity,
                "priority": PRIORITY.get(req["priority"], "P2"),
                "steps": steps,
                "expected_results": expected,
                "automation": "Pending",
                "source": source,
                "status": "Draft",
            }
        )


def design_for(d: Designer, req: dict[str, Any]) -> None:
    text = req["text"]
    d.add(req, f"Valid case: {text}"[:120], "EP", "Positive",
          ["Prepare data that satisfies the rule", "Perform the action"], [f"Accepted: {text}"])  # fmt: skip

    for subject, lo, hi, unit in RANGE.findall(text):
        lo_i, hi_i = int(lo), int(hi)
        if hi_i <= lo_i:
            continue
        subject = (
            re.sub(r"\b(optional|required|is|are|must|be|and|or)\b", "", subject).strip() or "value"
        )
        unit = unit.strip() or ("characters" if lo_i >= 2 else "")
        for value, ok in ((lo_i - 1, False), (lo_i, True), (hi_i, True), (hi_i + 1, False)):
            d.add(req, f"{subject.capitalize()} length bva {value} {unit} (allowed {lo_i}-{hi_i})".replace("  ", " "),
                  "BVA", "Edge" if ok else "Negative", [f"Set {subject} to {value} {unit}", "Perform the action"],
                  ["Accepted" if ok else "Rejected with a clear validation message"])  # fmt: skip

    for limit, unit in LIMIT.findall(text):
        n, unit = int(limit), unit.strip() or "items"
        d.add(
            req,
            f"Limit reached: {n} {unit}",
            "BVA",
            "Edge",
            [f"Use exactly {n} {unit}"],
            ["Accepted"],
        )
        d.add(req, f"Limit exceeded: {n + 1} {unit}", "BVA", "Negative", [f"Use {n + 1} {unit}"],
              ["Rejected with a clear message"])  # fmt: skip

    for limit, unit in WITHIN.findall(text):
        n = int(limit)
        d.add(req, f"Inside the window: {n} {unit} minus 1 minute", "BVA", "Edge",
              [f"Set the clock to just inside {n} {unit}", "Perform the action"], ["Allowed"])  # fmt: skip
        d.add(req, f"Outside the window: {n} {unit} plus 1 minute", "BVA", "Negative",
              [f"Set the clock to just after {n} {unit}", "Perform the action"], ["Refused"])  # fmt: skip

    if ROLE.search(text):
        d.add(req, f"Unauthorised role is refused: {text}"[:120], "DT", "Negative",
              ["Log in as a role the rule excludes", "Attempt the action"],
              ["HTTP 403 or 404; nothing changes; no data leaks"])  # fmt: skip

    if STATE.search(text):
        d.add(req, f"Illegal state change is refused: {text}"[:120], "ST", "Negative",
              ["Put the item in a status where the move is not allowed", "Attempt the move"],
              ["HTTP 409 INVALID_TRANSITION; status unchanged; history unchanged"])  # fmt: skip

    for http, code in CODE.findall(text):
        d.add(req, f"Error contract: returns {http or code}", "EP", "Negative",
              ["Trigger the error condition through the API"],
              [f"Response uses {http or code} with the standard error body"])  # fmt: skip

    if not (RANGE.search(text) or LIMIT.search(text) or ROLE.search(text)):
        d.add(req, f"Invalid case: {text}"[:120], "EP", "Negative",
              ["Prepare data that breaks the rule", "Perform the action"],
              ["Rejected; clear message; no partial save"])  # fmt: skip


def add_use_case(d: Designer, story: dict[str, Any], reqs: list[dict[str, Any]]) -> None:
    if reqs:
        d.add(reqs[0], f"Main flow: {story['summary']}", "UC", "Positive",
              ["Log in as the story's user", story["story"]],
              ["The goal in the story is reached", "Notifications and history are recorded"])  # fmt: skip
        d.cases[-1]["requirements"] = [r["id"] for r in reqs]
        d.cases[-1]["type"] = "End-to-end"


def llm_extras(
    d: Designer, stories: list[dict[str, Any]], reqs: list[dict[str, Any]], r: Run
) -> None:
    try:
        out = llm.ask_json(
            "You are a test designer using EP, BVA, decision tables and state transitions.",
            "Suggest at most 2 extra negative or edge test cases per requirement that the list below "
            'misses, as JSON [{"requirement": "<id>", "title": "...", "technique": "EP|BVA|DT|ST|UC", '
            '"steps": ["..."], "expected": ["..."]}]. Requirements:\n'
            + "\n".join(f"{q['id']}: {q['text']}" for q in reqs),
        )
    except llm.LLMUnavailable as err:
        r.log(NAME, "llm skipped", reason=str(err))
        return
    by_id = {q["id"]: q for q in reqs}
    added = 0
    for c in out if isinstance(out, list) else []:
        req = by_id.get(c.get("requirement")) if isinstance(c, dict) else None
        if not req or not c.get("title"):
            continue
        tech = c.get("technique") if c.get("technique") in {"EP", "BVA", "DT", "ST", "UC"} else "EP"
        d.add(req, str(c["title"])[:120], tech, "Negative",
              [str(s)[:200] for s in c.get("steps", [])][:6] or ["See title"],
              [str(e)[:200] for e in c.get("expected", [])][:4] or ["See title"], source="llm")  # fmt: skip
        added += 1
    r.log(NAME, "llm cases added", count=added, model=llm.model_name())


def run(r: Run) -> dict[str, Any]:
    data = r.read("01_requirements.json")
    reqs, stories = data["requirements"], data["stories"]
    module = reqs[0]["module"] if reqs else "QA"
    d = Designer(module)
    for story in stories:
        story_reqs = [q for q in reqs if q["story"] == story["id"]]
        for q in story_reqs:
            design_for(d, q)
        add_use_case(d, story, story_reqs)
    if r.llm and llm.available():
        llm_extras(d, stories, reqs, r)
    r.write("02_test_cases.yaml", d.cases)
    techniques: dict[str, int] = {}
    for c in d.cases:
        techniques[c["technique"]] = techniques.get(c["technique"], 0) + 1
    r.log(NAME, "done", summary=f"{len(d.cases)} test cases {techniques}")
    return {"cases": len(d.cases), "techniques": techniques}
