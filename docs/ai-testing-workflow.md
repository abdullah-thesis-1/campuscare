# AI testing workflow (deliverables 5 and 6)

CampusCare is tested by nine collaborating agents: an orchestrator and eight specialists. The work
passes from agent to agent, and three human approval gates stop AI output from reaching Jira or the
test suite unchecked.

```mermaid
flowchart LR
    S[(Backlog / Jira story)] --> A1[1 Requirement agent]
    A1 --> G1{{Gate 1<br/>open questions}}
    G1 --> A2[2 Test design agent]
    A2 --> A3[3 Test review agent]
    A3 --> G2{{Gate 2<br/>test cases}}
    G2 --> A4[4 Automation agent]
    A4 --> A5[5 Execution agent]
    A5 --> A6[6 Failure analysis agent]
    A6 --> A7[7 Defect agent]
    A7 --> G3{{Gate 3<br/>defect drafts}}
    G3 -->|approved| J[(Jira Bugs)]
    G3 --> A8[8 Reporting agent]
    A8 --> R[Report + RTM + metrics]
    O[0 Orchestrator] -.controls.-> A1 & A2 & A3 & A4 & A5 & A6 & A7 & A8
```

## The agents

| # | Agent | Input | Output (in the run folder) |
|---|---|---|---|
| 0 | Orchestrator | story or epic ID | run folder, `gates.json`, `pipeline_log.jsonl` |
| 1 | Requirement | `planning/backlog.yaml` | `01_requirements.json`, `01_open_questions.md` |
| 2 | Test design | requirements | `02_test_cases.yaml` (EP, BVA, DT, ST, UC) |
| 3 | Test review | requirements + cases | `03_review.md` (score /100, pass mark 80) |
| 4 | Automation | approved cases + `tests/` | `04_automation_map.json`, `04_generated/` skeletons |
| 5 | Execution | pytest markers | `05_execution/junit.xml`, Allure results, flaky reruns |
| 6 | Failure analysis | execution results | `06_failures.json` (product bug, test code, locator, environment, flaky) |
| 7 | Defect | product-bug failures | `07_defects.md`, Jira Bugs after Gate 3 |
| 8 | Reporting | the whole run | `08_report.md`, `08_rtm.csv`, `08_metrics.json` |

## Two ways to use the agents

**1. The pipeline (repeatable, used in CI and the demo).** Run it from the project folder:

```powershell
python -m qa.pipeline US-CMP-005          # one story
python -m qa.pipeline EP-CMP --e2e        # a whole epic, including browser tests
python -m qa.pipeline EP-CMP --jira       # create approved defects in Jira
python -m qa.pipeline EP-CMP --llm        # also ask an LLM (GitHub Models, needs GITHUB_TOKEN)
```

At each gate you can approve, open the file to read or edit it, or reject. A rejection stops the
run, and the decision is recorded.

**2. The Copilot agents (interactive, in VS Code).** `.github/agents/*.agent.md` defines the same
nine agents for GitHub Copilot Chat. Each one has its own goal, inputs, outputs and guardrails, plus
hand-off buttons to the next agent. `.vscode/mcp.json` connects them to Jira (`mcp-atlassian`) and a
real browser (`@playwright/mcp`), so the automation and failure-analysis agents can open the app and
inspect pages.

## AI governance (constitution Article 10)

- The rules-based model works offline. The LLM is optional, its output is marked `source: llm`, and
  it never sees confidential complaint text.
- Every AI output is a draft until a person approves it at a gate. Gate decisions record who
  approved and when.
- Generated test code stays in the run folder until a developer reviews it and moves it into
  `tests/`.
- Bugs are created in Jira only for drafts approved at Gate 3, and only with `--jira`.
- The workflow is tested too: `tests/unit/test_qa_agents.py`.

## Quality dashboard and project RTM (deliverables 9 and 3)

```powershell
python -m qa.dashboard --run-tests          # run the tests, then build reports/dashboard.html
python -m qa.dashboard --run-tests --jira   # include live Jira Bugs
```

The dashboard shows:

- pass rate, tests executed, code coverage (overall and per app)
- documented test cases (target 570) by technique
- requirements passing and backlog progress per sprint
- failures, classified by the failure-analysis agent
- defects from Jira
- every AI workflow run with its gate decisions
- traceability per story

`reports/rtm.csv` is the project-wide traceability matrix: one row per acceptance criterion, showing
story, epic, test cases, scripts and status. CI builds both on every push and uploads them as the
`quality-dashboard` artifact.

Approved test cases from Gate 2 are saved to `tests/test_cases/ai/<target>.yaml`, so each run grows
the documented catalogue.
