# Feature specifications (spec-driven development)

Each feature follows the cycle from the course slides:
**Constitution → Specify (`spec.md`) → Clarify → Plan (`plan.md`) → Tasks (`tasks.md`) → Implement → Validate.**

| Feature | Status | How the spec was produced |
|---|---|---|
| 001-accounts | Delivered (Sprint 1) | **Reverse spec**: written after the code, from the constitution (Art. 9) and the implementation |
| 002-complaints | Delivered (Sprint 2) | **Reverse spec**: written after the code, same sources |
| 003-appointments | Planned (Sprint 3) | **Forward spec**: written before any code. Clarify step = requirement agent (`python -m qa.pipeline EP-APT`, Gate 1) |

Clarify is done by the requirement agent's open questions (`qa/runs/*/01_open_questions.md`).
Validate is done by the AI testing workflow and CI. Requirement IDs (FR-…) refer to `docs/SRS.md`.
