# Defect report and analysis (deliverable 8)

CampusCare – Smart Campus Service Portal · Sprints 1–2 plus quality engineering · December 2026

This report lists every defect found while building and testing CampusCare. It records where each
was found, how it was classified, its severity and root cause, and what changed to stop it coming
back. Defects come from four sources:

- the AI testing workflow (with Jira),
- the automated test suites (unit, API, Playwright),
- the non-functional checks (accessibility, fuzzing, cross-browser),
- the quality gates (pre-commit and CI).

## 1. Process

```mermaid
flowchart LR
    F[Test fails] --> A[Failure-analysis agent classifies]
    A -->|PRODUCT_BUG / UNKNOWN| D[Defect agent drafts report]
    A -->|TEST_CODE / LOCATOR_OR_TIMING / ENVIRONMENT / FLAKY| T[Fix the test or the environment - no Jira bug]
    D --> G{{Gate 3: human review}}
    G -->|approved| J[Jira Bug created and linked to story]
    G -->|rejected| X[Draft closed]
    J --> FX[Developer fixes] --> RT[Re-test: failing test passes] --> C[Bug Done with fix comment]
```

| Severity | Meaning | Jira priority |
|---|---|---|
| S1 Critical | Security hole, data loss or unusable system | Highest |
| S2 Major | Core business rule broken or a smoke test fails | High |
| S3 Minor | Feature works but with a defect, including WCAG issues | Medium |
| S4 Trivial | Cosmetic, documentation or contract mismatch | Low |

Only product defects become Jira Bugs. Test-code, timing and environment failures are fixed where
they arise, so they don't pollute the defect data. Section 4 shows why that matters.

## 2. Defect log

### 2.1 Product defects

| ID | Found by | Severity | Description | Root cause | Fix | Status |
|---|---|---|---|---|---|---|
| **CC-51** | AI workflow run `20261212-041518-ep-cmp` → TC-CMP-013 | S2 | A sixth open complaint was accepted; the rule allows 5 (BR open-complaint limit, story US-CMP-001 / CC-18) | `MAX_OPEN_PER_STUDENT` set to 6 – a **seeded defect** to prove the workflow end to end | Value restored to 5; TC-CMP-013 passes | **Done** (Jira, with fix comment) |
| PD-02 | axe-core, TC-ACC-011 and TC-ACC-012 | S3 | Breadcrumb and inline links distinguishable by colour only (WCAG 1.4.1, axe `link-in-text-block`) on complaint detail and assign view | Global CSS removed link underlines | Links inside text underlined (`app.css`); 6/6 accessibility scans pass | Fixed |
| PD-03 | schemathesis fuzzing | S4 | OpenAPI schema for `POST /complaints/` documented no minimum length, while the service needs title ≥ 10 and description ≥ 30 | Rules enforced only in the service layer, not in the API serializer | `min_length` added to the serializer, so docs and behaviour now match | Fixed |
| PD-04 | Pre-commit Bandit (B308/B703) | S3 (review) | `mark_safe()` used in the icon template tag – possible XSS if input ever became user-controlled | Raw SVG markup assembled for icons | Reviewed: input is a fixed constant map, never user data. `mark_safe` isolated to one line with a justified `nosec` | Accepted after review |
| PD-05 | Workflow self-test (Gate 3) | S3 | Pressing Enter with no answer at Gate 3 was treated as "approve none" | Empty input passed the "list of numbers" check | Empty answers now re-prompt; covered by unit tests | Fixed |
| PD-06 | Demo use of the pipeline | S4 | Created Jira key not printed in the terminal (only in the log file) | Log summary missing the key | Key and URL now printed | Fixed |

### 2.2 Test-framework defects (not product bugs, so no Jira)

| ID | Found by | Category | Description | Fix |
|---|---|---|---|---|
| TD-01 | First pytest run | TEST_CODE | Test password `Campus#2026` rejected by the "too similar to email" validator (campus.edu.pk) – 4 tests | Test data changed to `Sprint#Ready26`. The validator was right: this is correct product behaviour |
| TD-02 | First E2E run | TEST_CODE | Base page called `page.context.selectors`, which doesn't exist in Playwright | Removed; Playwright's default `data-testid` attribute is used |
| TD-03 | E2E run | TEST_CODE | `@allure.step("…{self.PATH}")` and `{data.email}` placeholders raise `KeyError` | Step titles built inside the method / fixed titles (also keeps passwords out of reports) |
| TD-04 | Sprint 2 API tests | TEST_CODE | Unauthenticated-request test lacked DB access under `ATOMIC_REQUESTS` | `db` fixture added |
| TD-05 | Cross-browser (WebKit) | LOCATOR_OR_TIMING | Tests navigated before the login POST finished, so WebKit cancelled it (4 failures) | `_login` waits for the post-login URL |
| TD-06 | Cross-browser (WebKit) | LOCATOR_OR_TIMING | Same race on logout (1 failure) | `DashboardPage.logout()` waits for the login page – fixed once in the Page Object |
| TD-07 | AI workflow fuzzing setup | ENVIRONMENT | Fuzzer exceeded the 100/min user rate limit, so most calls got 429 | `--rate-limit 90/m`. The limit itself working is a security pass |

### 2.3 Tooling, configuration and process defects

| ID | Found by | Description | Fix |
|---|---|---|---|
| CD-01 | First pytest run | `allure-pytest` and `allure-pytest-bdd` both register `--alluredir` | Removed the BDD plugin from requirements |
| CD-02 | Coverage gate | 78% coverage, because seed command and dev/prod settings were counted | Excluded non-runtime files; coverage 83% (Sprint 1) → 89–90.5% |
| CD-03 | Pytest | PowerShell `-Encoding utf8` wrote a BOM into `pyproject.toml` | Rewritten without BOM; editing guidance updated |
| CD-04 | Unit tests | Case-insensitive `-replace` changed two invalid test values | Restored with `-creplace` |
| CD-05 | Allure 3 | Report refused to overwrite a non-empty folder | `report.bat` deletes the old report first |
| CD-06 | Pre-commit | detect-secrets flagged fake test credentials and local Docker defaults | Baseline file plus inline allowlist pragmas for test-only values |
| CD-07 | Git | 4,971 files staged: Allure raw results inside a forced run folder | Unstaged; evidence kept to report files only |
| CD-08 | Pre-commit | `perf.html` (942 KB) over the large-file limit; schemathesis cache staged | Both ignored; numbers kept in `perf_stats.csv` |
| CD-09 | Jira sync | Sprint 1 could not be started automatically (Jira-created sprint had no dates) | Script now sends dates when starting a sprint; Sprint 1 completed on the board |

## 3. Metrics

| Measure | Value |
|---|---|
| Product defects found | 6 (1 seeded S2, 2 × S3, 1 × S3 accepted after review, 2 × S4) |
| Product defects open | **0** |
| Defects escaped to a released build | **0** – all were caught by tests or quality gates before merge |
| Test-framework defects | 7 (TEST_CODE 4, LOCATOR_OR_TIMING 2, ENVIRONMENT 1) |
| Tooling/config/process defects | 9 |
| Mean time to fix (product) | Same working session for all; CC-51 ≈ 9 minutes from Jira creation to Done |
| Automated tests at the end | 342 unit/API/integration + 42 browser runs (3 browsers) + 1,953 fuzz requests + load test |
| Pass rate after fixes | 100% |
| Code coverage | 90.5% (gate 80%) |

### Where defects were found

| Detection point | Product | Test framework | Tooling/process | Total |
|---|---|---|---|---|
| Unit / API / integration tests | 0 | 2 | 4 | 6 |
| Playwright E2E (Chromium) | 0 | 2 | 0 | 2 |
| Cross-browser (Firefox, WebKit) | 0 | 2 | 0 | 2 |
| Accessibility (axe) | 1 | 0 | 0 | 1 |
| API fuzzing (schemathesis) | 1 | 1 | 0 | 2 |
| AI testing workflow | 2 (CC-51, PD-05) | 0 | 0 | 2 |
| Pre-commit hooks | 1 | 0 | 2 | 3 |
| Reporting, Git and Jira tooling | 1 | 0 | 3 | 4 |
| **Total** | **6** | **7** | **9** | **22** |

## 4. Analysis

**1. Most failures were not product bugs.**
- Of 22 problems, 16 (73%) were in tests, tooling or configuration.
- Without the failure-analysis agent's classification, these would have become false Jira bugs.
- The WebKit failures show this well. Five red tests looked like broken complaint pages but were
  timing races in the test code, so they were fixed in the Page Object Model, not reported as product bugs.

**2. Each extra test layer found something the others missed.**
- Unit and API tests didn't catch the WCAG issue; only axe did.
- Functional tests didn't catch the API contract gap; only fuzzing did.
- Chromium alone hid the timing races; WebKit exposed them.

This supports the constitution's layered strategy: unit, API, E2E, accessibility, fuzzing,
cross-browser and performance.

**3. The AI workflow catches business-rule regressions and keeps humans in control.**
- The seeded rule change (CC-51) was detected by a boundary-value test (5 allowed, 6 refused).
- It was classified correctly, drafted with steps, expected and actual results, and evidence.
- It was approved by a person at Gate 3, created in Jira, linked to its story, fixed and re-tested.

**4. Shift-left gates worked.**
- Pre-commit hooks (Ruff, Bandit, detect-secrets, file checks) stopped 3 problems before they
  reached GitHub.
- CI re-runs every check on each push.
- No defect reached a pushed commit unnoticed.

**5. Root-cause themes and prevention.**

| Theme | Example | Prevention now in place |
|---|---|---|
| Rule lives in one layer only | PD-03 schema vs service | Field rules shared by form, serializer and service; fuzzing in the release checklist |
| Visual-only cues | PD-02 colour-only links | axe scans on 10 pages in CI; link underline rule |
| Asynchronous browser behaviour | TD-05/06 races | Waits inside Page Objects, never in individual tests; WebKit in the release run |
| Windows shell pitfalls | CD-03/04 BOM, case-insensitive replace | Edit files in VS Code; use `-creplace` and BOM-free writes |
| Secrets in tests | CD-06 | Baseline plus explicit allowlist only for fake test values; real token only in environment variables |

## 5. Evidence

- Jira: CC-51 (Bug, Done, linked to CC-18, labels `ai-drafted defect tc-cmp-013 us-cmp-001`).
- AI run folder: `qa/runs/20261212-041518-ep-cmp/`, containing:
  - `06_failures.json`
  - `07_defects.md`
  - `gates.json`
  - `08_report.md`
  - `pipeline_log.jsonl` (records the `bug created CC-51` event)
- Non-functional evidence: `docs/evidence/` (performance stats, cross-browser JUnit, fuzz output).
- Quality dashboard: `reports/dashboard.html`, also built by CI as the `quality-dashboard` artifact.
