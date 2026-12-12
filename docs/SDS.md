# Software Design Specification (SDS)

**CampusCare – Smart Campus Service Portal** · Version 1.0 · December 2026
Organised by the design viewpoints of IEEE 1016-2009. Requirements: `docs/SRS.md`.

## Contents

1. Context
2. Architecture and composition
3. Technology stack
4. Logical design (data model)
5. Interface design (UI and API)
6. Interaction design (sequences)
7. State dynamics
8. Algorithms
9. Security design
10. Deployment
11. Quality and test design
12. Design decisions (ADRs)

---

## 1. Context viewpoint

```mermaid
flowchart TB
    subgraph Users
      S([Student]) ; ST([Staff]) ; DH([Dept head]) ; AD([Admin])
    end
    subgraph CampusCare
      UI[Web UI - Django templates + Bootstrap]
      API[REST API - DRF /api/v1 + OpenAPI]
      SVC[Service layer - business rules]
      JOBS[Celery worker + beat]
    end
    Users --> UI
    EXT([Other clients]) --> API
    UI --> SVC
    API --> SVC
    SVC --> DB[(PostgreSQL 18)]
    SVC --> REDIS[(Redis 7.4)]
    REDIS --> JOBS
    JOBS --> SMTP[SMTP / Mailpit]
    QA[AI testing workflow - qa/] --> API
    QA --> JIRA[(Jira CC)]
    COP[Copilot agents via MCP] --> JIRA
    COP --> BR[Playwright browser]
```

## 2. Composition viewpoint

### 2.1 Layers
Requests flow **view or API → service → model**. Views and API classes only handle HTTP.
All rules live in `services.py` and `policies.py`, and forms, serializers and services share one
rule function (`field_errors`), so the web and the API cannot disagree.

```mermaid
flowchart LR
    V[views.py / api.py] --> F[forms.py / serializers.py]
    V --> P[policies.py - who may see/act]
    V --> S[services.py - business rules]
    F --> S
    S --> T[transitions.py - state machine]
    S --> SLA[sla.py - business hours]
    S --> AI[ai.py - local model]
    S --> M[models.py]
    S --> N[notifications.services]
    S --> AU[administration.services.audit]
```

### 2.2 Django apps (`src/apps/`)

| App | Responsibility | Key modules |
|---|---|---|
| `core` | Landing, dashboards, health check, error pages, request ID and CSP middleware, role navigation, UI template tags, base exceptions | `middleware.py`, `exceptions.py`, `permissions.py`, `context_processors.py` |
| `accounts` | Custom user (e-mail login, roles), registration, verification, login with lockout, password reset and history, profile, JWT API | `models.py`, `services.py`, `validators.py`, `api.py` |
| `administration` | Departments, categories, SLA rules, holidays, append-only audit log | `models.py`, `services.audit()` |
| `notifications` | In-app notifications, e-mail log, background e-mail task with retries | `services.notify()`, `tasks.send_email_task` |
| `complaints` | Complaint lifecycle, attachments, comments, feedback, SLA, AI suggestions, API, queue | `services.py`, `transitions.py`, `policies.py`, `sla.py`, `ai.py`, `tasks.py` |
| `appointments` *(planned)* | Slots, bookings, waitlist, attendance | – |

### 2.3 Quality-engineering components (`qa/`, `tests/`, `scripts/`)

| Component | Purpose |
|---|---|
| `qa/pipeline.py` + `qa/agents/*` | Orchestrator plus 8 agents with 3 human gates |
| `qa/dashboard.py`, `qa/rtm.py`, `qa/catalogue.py` | Quality dashboard, project RTM, test-case catalogue |
| `tests/` | Unit, integration, API, Playwright E2E (Page Object Model), security, accessibility, performance |
| `.github/agents/*.agent.md`, `.vscode/mcp.json` | Copilot agents and MCP servers (Jira, Playwright) |
| `scripts/jira_sync.py` | Backlog and sprints into Jira |

## 3. Technology stack

| Concern | Choice |
|---|---|
| Language and framework | Python 3.13, Django 5.2 LTS, Django REST Framework 3.16, simplejwt, drf-spectacular |
| Data | PostgreSQL 18 (SQLite in-memory for unit tests), Redis 7.4 |
| Background jobs | Celery 5.5 + django-celery-beat |
| UI | Server-rendered templates, Bootstrap 5.3, small vanilla JS (AI suggestion) |
| Testing | pytest 9, pytest-django, pytest-xdist, Playwright 1.65 (POM), axe-core, factory_boy, time-machine, Locust, schemathesis, Allure 3 |
| Quality gates | Ruff, Bandit, detect-secrets, pre-commit, coverage ≥ 80%, GitHub Actions |
| Tooling | Docker Desktop (WSL 2), uv, Jira Cloud, VS Code + GitHub Copilot + MCP |

## 4. Logical viewpoint – data model

```mermaid
erDiagram
    DEPARTMENT ||--o{ USER : employs
    DEPARTMENT ||--o{ CATEGORY : "default for"
    DEPARTMENT ||--o| USER : "headed by"
    USER ||--o{ COMPLAINT : submits
    USER ||--o{ COMPLAINT : "assigned to"
    DEPARTMENT ||--o{ COMPLAINT : owns
    CATEGORY ||--o{ COMPLAINT : classifies
    COMPLAINT ||--o{ COMPLAINT_STATUS_HISTORY : records
    COMPLAINT ||--o{ COMPLAINT_COMMENT : has
    COMPLAINT ||--o{ COMPLAINT_ATTACHMENT : has
    COMPLAINT ||--o| COMPLAINT_FEEDBACK : rated
    COMPLAINT ||--o{ AI_PREDICTION : "predicted for"
    USER ||--o{ NOTIFICATION : receives
    USER ||--o{ PASSWORD_HISTORY : keeps
    USER ||--o{ ACCOUNT_TOKEN : "verify/reset"
    USER ||--o{ AUDIT_LOG : "actor of"

    USER {
      uuid id PK
      string email UK "case-insensitive unique"
      string full_name
      string role "STUDENT, STAFF, DEPT_HEAD or ADMIN"
      string student_id UK "required for students"
      uuid department_id FK
      int failed_logins
      datetime locked_until
      datetime email_verified_at
    }
    COMPLAINT {
      uuid id PK
      string reference_no UK "CMP-YYYY-NNNNNN"
      string title
      text description
      string priority "LOW to CRITICAL"
      string status "8 states"
      bool is_confidential
      bool is_anonymous
      datetime first_response_due
      datetime resolution_due
      int paused_seconds
      bool sla_breached
      int escalation_level
      int reopen_count "max 2 (check constraint)"
    }
    SLA_RULE {
      string priority UK
      int first_response_hours
      int resolution_hours
      bool business_hours_only
      int warn_at_percent
    }
    AUDIT_LOG {
      uuid id PK
      string event
      string target
      json details
      string ip_address
    }
```

**Constraints:**
- unique case-insensitive e-mail,
- students must have a student ID,
- `reopen_count ≤ 2`,
- rating between 1 and 5,
- reference numbers from a locked yearly counter (`ReferenceCounter`, `SELECT … FOR UPDATE`), so they have no gaps or duplicates.

**Indexes:** (department, status), (student, status), (assignee, status), and the account-token lookup.

## 5. Interface viewpoint

### 5.1 Web UI
33 approved screens (design canvas). Delivered so far:
- login, register, verify, forgot and reset password, profile, notifications,
- student, staff, head and admin dashboards,
- new complaint, my complaints, complaint detail (with actions), complaint queue.

Every control has a `data-testid` for Playwright, statuses show colour **and** text, and links in
text are underlined (WCAG 1.4.1).

### 5.2 REST API (`/api/v1/`)

| Method | Path | Purpose | Main errors |
|---|---|---|---|
| POST | `auth/register/`, `auth/login/`, `auth/refresh/`, `auth/logout/` | Account and JWT lifecycle | 400, 401, 423, 429 |
| GET/PATCH | `auth/me/` | Own profile (role not editable) | 401 |
| GET/POST | `complaints/` | List (filters `status`, `priority`, `category`, `search`, `ordering`) / create | 400, 403, 409 duplicate, 413, 415, 422 limit |
| GET | `complaints/{id}/` | Detail with history and allowed actions | 404 |
| POST | `complaints/{id}/transition/` | Change status | 400, 403, 409 `INVALID_TRANSITION` |
| GET/POST | `complaints/{id}/comments/` | Comments (internal hidden from students) | 403, 404 |
| POST | `complaints/suggest/` | AI category and priority suggestion | 503 `AI_UNAVAILABLE` |
| GET/POST | `notifications/`, `notifications/unread-count/`, `notifications/read-all/` | Notifications | 401 |

Errors use one body: `{"error": {"code", "message", "details", "request_id"}}`. The OpenAPI 3
schema is at `/api/schema/`, with docs at `/api/docs/`.

## 6. Interaction viewpoint

### 6.1 Submit a complaint with AI suggestion

```mermaid
sequenceDiagram
    actor S as Student
    participant UI as Browser (complaint_form.js)
    participant API as SuggestAPI
    participant V as new_complaint view
    participant SV as complaints.services
    participant DB as PostgreSQL
    participant N as notifications
    S->>UI: types title and description
    UI->>API: POST /complaints/suggest/ (debounced)
    API->>SV: record_suggestion()
    SV->>DB: insert AIPrediction
    API-->>UI: category, confidence, priority
    S->>UI: Use suggestion, Submit
    UI->>V: POST /complaints/new/
    V->>SV: submit_complaint(...)
    SV->>SV: field_errors, check_upload, open-limit, find_duplicate
    SV->>DB: lock counter, insert Complaint + history + attachments + AIPrediction
    SV->>N: notify student and head (e-mail on commit)
    V-->>S: redirect to detail (CMP-2026-000123)
```

### 6.2 Assign and resolve (state change)

```mermaid
sequenceDiagram
    actor DH as Dept head
    actor ST as Staff
    participant V as change_status view
    participant SV as services.transition
    participant T as transitions.RULES
    participant DB as DB
    DH->>V: POST to_status=ASSIGNED, assignee
    V->>SV: transition(c, DH, ASSIGNED, assignee)
    SV->>DB: SELECT ... FOR UPDATE
    SV->>T: rule_for(SUBMITTED, ASSIGNED) and allows(DH)?
    SV->>SV: assignee active staff of department? set first_responded_at
    SV->>DB: save + history + audit (actor, IP)
    SV-->>DH: Status is now Assigned (student and assignee notified)
    ST->>V: POST IN_PROGRESS, then RESOLVED + note
    V->>SV: transition(...) checks assignee and note length
```

### 6.3 AI testing workflow
See `docs/ai-testing-workflow.md`. The orchestrator runs these agents in order:
1. requirement → **Gate 1**
2. test design → review → **Gate 2**
3. automation → execution → failure analysis → defect → **Gate 3**
4. Jira → reporting

## 7. State dynamics viewpoint
The complaint state machine is `transitions.RULES` (SRS §5.2). Each rule declares:
- who may act: owner, assignee, or manager (department head or admin),
- the note length required (reject 10–500, hold 10–500, resolve 20–1000, reopen 10–500),
- whether an assignee is required.

`policies.available_actions()` derives the buttons shown in the UI from the same table, so the
UI and the rules cannot diverge.

## 8. Algorithm viewpoint

| Algorithm | Design |
|---|---|
| Business-hours deadline (`sla.add_business_seconds`) | Walks forward day by day. On workdays (Mon–Fri, not a holiday) it consumes up to 09:00–17:00 until the required seconds are used; Critical uses wall-clock time. On-hold and waiting-for-student time is added to `paused_seconds` and the deadline is recalculated. |
| SLA sweep (`run_sla_sweep`, every 5 min) | Computes percent used = (business seconds since submission − paused) ÷ window. It warns at the rule's `warn_at_percent` (80), flags breach and escalates to the head at 100% (or first response missed), and escalates to admins at 150%. Flags make it idempotent. |
| AI category (`ai.classify`) | A weighted keyword model per category; the title counts twice and prefix matching is used for longer words. Confidence = 0.5·strength + 0.5·margin over the runner-up, and the threshold is 0.6. Priority comes from urgency words with word boundaries and is capped at High. |
| Duplicate detection | `difflib.SequenceMatcher` ratio on normalised title + description against the student's open complaints from the last 7 days; the threshold is 0.85. |
| Attachment check | Extension allow-list, size ≤ 5 MB, then magic bytes (JPEG `FF D8 FF`, PNG signature, `%PDF`). |
| Reference number | Per-year counter row locked with `select_for_update`, formatted `CMP-YYYY-NNNNNN`. |

## 9. Security design (OWASP Top 10 mapping)

| Risk | Control |
|---|---|
| A01 Access control | Role decorators; `policies.visible_complaints()` scopes every query, so other users' objects give 404 (no IDOR); CSRF on forms; serializers whitelist fields (no mass assignment) |
| A02 Crypto | Argon2 password hashing, signed JWT with refresh blacklist, hashed one-time tokens (SHA-256) |
| A03 Injection | ORM only (no raw SQL); auto-escaped templates; JSON passed to JS with `json_script` |
| A04 Insecure design | Lockout after 5 failures, scoped rate limits (login 10/min, register 5/h, user 100/min), duplicate and limit rules |
| A05 Misconfiguration | CSP without `unsafe-eval` and with `frame-ancestors 'none'`, X-Frame-Options DENY, nosniff, Referrer-Policy, friendly error pages, environment-based settings |
| A07 Authentication | HttpOnly + SameSite cookies, 30-minute idle session, generic login errors, verified e-mail required |
| A08 Integrity | Uploads checked by content; dependencies pinned with `uv pip compile`; pip-audit available in dev tools |
| A09 Logging | Append-only audit log with actor, IP and request ID; request ID in every log line and response |

## 10. Deployment viewpoint

```mermaid
flowchart LR
    subgraph Laptop / demo host
      subgraph Docker Compose
        DB[(postgres:18-alpine)]
        RD[(redis:7.4-alpine)]
        MP[mailpit]
        WEB[web - gunicorn, profile app]
        WK[worker - celery]
        BT[beat - celery beat]
      end
      DEV[runserver - local dev]
    end
    GH[GitHub Actions CI] -->|postgres service| TESTS[pytest + Playwright + dashboard]
    TESTS --> ART[(Artifacts: Allure, coverage, quality-dashboard)]
```

Configuration comes from `.env` (never committed); `docker-compose.yml` runs the infrastructure.

## 11. Quality and test design

- **Test pyramid**: unit (rules, SLA, AI), integration (views, forms, DB), API (DRF client), E2E (Playwright with Page Object Model: `tests/e2e/pages`), non-functional (security, accessibility, performance, fuzzing, cross-browser).
- **Techniques**: EP, BVA, decision tables, state transition and use cases, all tagged on each test case.
- **Traceability**: every test carries `@pytest.mark.tc`, optionally `@pytest.mark.story`, plus Allure labels. Catalogues in `tests/test_cases/` (628 documented cases) and the RTM come from `qa/rtm.py`.
- **AI testing agents**: see `docs/ai-testing-workflow.md`.
- **Gates**: pre-commit (Ruff, Bandit, detect-secrets), CI (lint, Bandit, migrations check, tests, coverage ≥ 80%, Allure, dashboard).

## 12. Design decisions (ADRs)

| ADR | Decision | Reason |
|---|---|---|
| ADR-001 | Django monolith with service layer, not microservices | Small team, one database, transactional rules |
| ADR-002 | Server-rendered UI + REST API | Fast to build, accessible, testable with Playwright; the API serves other clients and fuzzing |
| ADR-003 | UUID primary keys and human reference numbers | Non-guessable IDs (IDOR defence) while staying readable for users |
| ADR-004 | State machine as a data table (`RULES`) | One source for rules, UI buttons and the 53 illegal-move tests |
| ADR-005 | Business-hours SLA computed in Python, not the database | Portable and unit-testable with fixed holidays |
| ADR-006 | `ATOMIC_REQUESTS` on; login views non-atomic | Consistent writes, while failed-login counters still persist |
| ADR-007 | Local keyword AI model with an optional LLM | Works offline, explainable, never sends confidential text; an LLM can be added behind `suggest()` |
| ADR-008 | E2E tests use pytest-django `live_server` | Self-contained, with no shared server state between runs |
| ADR-009 | Agents as a Python pipeline **and** Copilot agents with MCP | Repeatable in CI, and interactive in VS Code with Jira and browser access |
| ADR-010 | Human gates before Jira writes | AI output is a draft until approved (constitution Article 10) |
