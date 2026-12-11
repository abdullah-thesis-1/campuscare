"""Agent 1 - Requirement agent.

Reads the user stories for the target (a story ID such as US-CMP-001 or an epic such as EP-CMP),
normalises each acceptance criterion into a numbered requirement, and lists open questions where
a criterion is vague or untestable. Output feeds Gate 1.
"""

from __future__ import annotations

import re
from typing import Any

from qa import llm
from qa.common import Run, load_backlog, module_of

NAME = "requirement-agent"

VAGUE = [
    "fast", "quickly", "easily", "easy", "appropriate", "user-friendly", "friendly", "simple",
    "clear", "properly", "correctly", "etc", "as needed", "some", "many", "few", "good",
    "reasonable", "secure", "nice", "intuitive", "efficient",
]  # fmt: skip
MEASURABLE = re.compile(
    r"\d|\b(only|never|always|must|cannot|can't|required|unique|single)\b", re.I
)


def select_stories(target: str) -> list[dict[str, Any]]:
    backlog = load_backlog()
    stories = backlog["stories"]
    if target.upper().startswith("EP-"):
        chosen = [s for s in stories if s["epic"].upper() == target.upper()]
    else:
        chosen = [s for s in stories if s["id"].upper() == target.upper()]
    if not chosen:
        raise SystemExit(f"No story or epic called {target} in planning/backlog.yaml")
    return chosen


def questions_for(story: dict[str, Any], req_id: str, text: str) -> list[dict[str, str]]:
    found = []
    low = text.lower()
    vague = [w for w in VAGUE if re.search(rf"\b{re.escape(w)}\b", low)]
    if vague:
        found.append(
            {
                "requirement": req_id,
                "question": f"'{', '.join(vague)}' is not measurable. What exact value or rule is expected?",
                "source": "rules",
            }
        )
    if not MEASURABLE.search(text):
        found.append(
            {
                "requirement": req_id,
                "question": "No limit, value or rule to test against. What is the pass/fail condition?",
                "source": "rules",
            }
        )
    return found


def story_level_questions(story: dict[str, Any]) -> list[dict[str, str]]:
    text = " ".join(story["acceptance"]).lower()
    qs = []
    if not re.search(r"\b(error|reject|refus|cannot|not allowed|40\d|409|invalid|only)\b", text):
        qs.append(
            {
                "requirement": story["id"],
                "question": "What should happen when the input or action is invalid? No negative behaviour is stated.",
                "source": "rules",
            }
        )
    return qs


def run(r: Run) -> dict[str, Any]:
    stories = select_stories(r.target)
    requirements, questions = [], []
    for s in stories:
        for n, ac in enumerate(s["acceptance"], start=1):
            req_id = f"{s['id']}-AC{n}"
            requirements.append(
                {
                    "id": req_id,
                    "story": s["id"],
                    "module": module_of(s["id"]),
                    "priority": s.get("priority", "Medium"),
                    "text": ac,
                }
            )
            questions += questions_for(s, req_id, ac)
        questions += story_level_questions(s)

    if r.llm and llm.available():
        try:
            extra = llm.ask_json(
                "You are a senior QA analyst reviewing user stories for ambiguity.",
                "List at most 3 open questions per story as JSON "
                '[{"requirement": "<story id>", "question": "..."}]. Stories:\n'
                + "\n".join(
                    f"{s['id']}: {s['story']} Criteria: {'; '.join(s['acceptance'])}"
                    for s in stories
                ),
            )
            ids = {s["id"] for s in stories}
            for q in extra if isinstance(extra, list) else []:
                if isinstance(q, dict) and q.get("requirement") in ids and q.get("question"):
                    questions.append(
                        {
                            "requirement": q["requirement"],
                            "question": str(q["question"])[:300],
                            "source": "llm",
                        }
                    )
            r.log(NAME, "llm questions added", model=llm.model_name())
        except llm.LLMUnavailable as err:
            r.log(NAME, "llm skipped", reason=str(err))

    r.write(
        "01_requirements.json",
        {"target": r.target, "stories": stories, "requirements": requirements},
    )
    md = [f"# Open questions for {r.target}", "", "Answer or accept each one at Gate 1.", ""]
    md += [f"- **{q['requirement']}** ({q['source']}): {q['question']}" for q in questions] or [
        "- None found."
    ]
    r.write("01_open_questions.md", "\n".join(md) + "\n")
    summary = (
        f"{len(stories)} stories, {len(requirements)} requirements, {len(questions)} open questions"
    )
    r.log(NAME, "done", summary=summary)
    return {"stories": len(stories), "requirements": len(requirements), "questions": len(questions)}
