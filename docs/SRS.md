# Software Requirements Specification (SRS)

**CampusCare – Smart Campus Service Portal** · Version 1.0 · December 2026
Prepared following ISO/IEC/IEEE 29148:2018. Source of truth for rules: `CampusCare Constitution`, Article 9.

## Contents

1. Introduction
2. Overall description
3. External interface requirements
4. Functional requirements
5. Business rules
6. Non-functional requirements
7. Data requirements
8. Use cases
9. Traceability

---

## 1. Introduction

### 1.1 Purpose
This SRS states what CampusCare must do and how well it must do it. It is written for the
development team, testers (including the AI testing agents), the course examiner and future
maintainers. Every requirement has an ID and traces to a Jira story and to test cases
(section 9, `reports/rtm.csv`).

### 1.2 Scope
CampusCare replaces paper and e-mail handling of student complaints and office appointments at a
university. It lets students raise and track complaints, lets departments assign and resolve them
within deadlines, lets students book appointments with service offices, and gives administrators
analytics.

- **Release 1** (this document's delivered scope): accounts and access, complaints, AI assistance,
  notifications.
- **Planned scope**: appointments (Sprint 3) and administration/analytics (Sprint 4). These are
  specified here and marked *Planned*.

### 1.3 Definitions

| Term | Meaning |
|---|---|
| SLA | Service level agreement: the deadline for first response and resolution of a complaint |
| Business hours | Monday–Friday 09:00–17:00 Asia/Karachi, excluding holidays |
| Department head (DH) | Staff member who manages a department's complaint queue |
| Gate | A point in the AI testing workflow where a person must approve AI output |
| Reference number | Human-readable complaint ID `CMP-YYYY-NNNNNN` |

### 1.4 References
- CampusCare Constitution (project rules, Articles 0–19)
- CampusCare Master Technical Prompt (stack and engineering standards)
- `planning/backlog.yaml` and Jira project **CC** (42 user stories, 8 Epics)
- `docs/SDS.md` (design), `docs/ai-testing-workflow.md`, `docs/non-functional-testing.md`, `docs/defect-analysis.md`
- WCAG 2.1, OWASP Top 10 2021, ISO/IEC 25010

---

## 2. Overall description

### 2.1 Product perspective
CampusCare is a stand-alone web application with a REST API. It uses:
- PostgreSQL for data,
- Redis and Celery for background jobs (e-mail, SLA checks),
- an SMTP server for e-mail (Mailpit in development).

It integrates with Jira for quality engineering (backlog and defects), but not for day-to-day use.

```mermaid
flowchart LR
    S([Student]) & ST([Staff]) & DH([Department head]) & A([Admin]) --> W[CampusCare web UI]
    W --> APP[Django application]
    API[REST API /api/v1] --> APP
    APP --> DB[(PostgreSQL 18)]
    APP --> R[(Redis)] --> C[Celery worker and beat]
    C --> M[SMTP / Mailpit]
    QA[AI testing workflow] --> APP
    QA --> J[(Jira CC)]
```

### 2.2 Product functions (summary)
1. Register, verify e-mail, log in, reset password, manage profile; access by role.
2. Submit complaints with attachments; AI category/priority suggestion; duplicate warning.
3. Route, assign, work, put on hold, resolve, confirm/rate, reopen, withdraw, reject complaints.
4. Track deadlines in business hours and escalate late complaints.Fixed in commit 905925a: serializer min_length added. Fuzz re-run: 863 cases passed, 0 server errors.
5. Comment (public and internal), confidential and anonymous handling.
6. In-app and e-mail notifications.
7. *(Planned)* Book, cancel, reschedule appointments; waitlist; staff availability.
8. *(Planned)* Admin analytics, user/department/SLA management, audit log screen.

### 2.3 User classes

| Class | Description | Key permissions |
|---|---|---|
| Student | Registered with a campus e-mail and student ID | Own complaints and appointments only |
| Staff | Works in one department | Own assigned complaints; read non-confidential department complaints |
| Department head | Leads one department | All complaints of the department; assign, reassign, reject |
| Admin | System administrator | Everything; user and configuration management |
| Anonymous visitor | Not logged in | Landing, login, registration, password reset |

### 2.4 Operating environment
- **Server**: Python 3.13, Django 5.2 LTS, PostgreSQL 18, Redis 7.4, Docker.
- **Clients**: current Chrome, Edge, Firefox and Safari (WebKit), desktop and mobile widths ≥ 360 px.

### 2.5 Design and implementation constraints
- Layered architecture with business rules only in the service layer.
- All configuration and secrets come from environment variables. Secrets are never committed (pre-commit detect-secrets).
- Every pull request passes Ruff, Bandit, migrations check, tests and coverage ≥ 80% in CI.
- AI output is always a draft until a person approves it (constitution Article 10).

### 2.6 Assumptions and dependencies
- The university provides an SMTP relay and the list of departments and categories (seeded for the demo).
- Holidays are entered by administrators. Deadlines depend on that list being correct.

---

## 3. External interface requirements

| ID | Interface | Requirement |
|---|---|---|
| EI-01 | Web UI | Server-rendered HTML with Bootstrap 5.3. Every interactive element has a stable `data-testid`. Layout follows the approved 33-screen design. |
| EI-02 | REST API | JSON under `/api/v1/`, JWT bearer authentication (access + refresh, refresh blacklisted on logout), OpenAPI 3 schema at `/api/schema/`. |
| EI-03 | Error format | Every API error returns `{"error": {"code", "message", "details", "request_id"}}` with the matching HTTP status (400, 401, 403, 404, 409, 413, 415, 422, 429). |
| EI-04 | E-mail | Transactional e-mails sent in the background with 3 retries; every send recorded in `EmailLog`. |
| EI-05 | Jira | QA tooling only. Backlog sync and defect creation through the Jira REST API, and Copilot agents through MCP (`mcp-atlassian`). |

---

## 4. Functional requirements

Priority uses MoSCoW: **M** must, **S** should, **C** could. Status: **D** delivered, **P** planned.

### 4.1 Accounts and access (Epic EP-AUTH)

| ID | Requirement | Story | Pri | Status |
|---|---|---|---|---|
| FR-AUTH-01 | The system shall let a student register with full name (3–50 letters), campus e-mail (unique, case-insensitive), student ID (format `22BSCS-0456`, unique), optional phone `03XXXXXXXXX`, department and password. | US-AUTH-001 | M | D |
| FR-AUTH-02 | Passwords shall be 8–64 characters with upper, lower, digit and special character. They shall not be similar to the user's attributes or match any of the last 3 passwords. | US-AUTH-001/005 | M | D |
| FR-AUTH-03 | New accounts shall be unverified until the e-mailed link is used. The link is single-use, valid 24 hours, and can be resent at most 3 times per hour. | US-AUTH-002 | M | D |
| FR-AUTH-04 | Login shall use e-mail and password. Wrong credentials give a generic message. Sessions expire after 30 minutes idle, or 14 days with *Remember me*. | US-AUTH-003 | M | D |
| FR-AUTH-05 | After 5 consecutive failed logins the account shall lock for 15 minutes, with a warning after the 3rd failure. Failures and locks are audited. | US-AUTH-004 | M | D |
| FR-AUTH-06 | Password reset shall give the same response whether or not the e-mail exists. The link is single-use and valid 30 minutes. | US-AUTH-005 | M | D |
| FR-AUTH-07 | Users shall edit their profile (not e-mail or ID), change password, export their data as JSON, and deactivate their account after explicit confirmation. | US-AUTH-006 | S | D |
| FR-AUTH-08 | Each role shall reach only its own pages, data and API objects. The wrong role gets HTTP 403, and objects of others are invisible (404). | US-AUTH-007 | M | D |
| FR-AUTH-09 | Users shall land on a role-specific dashboard after login. Staff land on their complaint queue. | US-AUTH-003 | S | D |

### 4.2 Complaints (Epic EP-CMP)

| ID | Requirement | Story | Pri | Status |
|---|---|---|---|---|
| FR-CMP-01 | A student shall submit a complaint with title (10–100), description (30–2000), category, priority (Low/Medium/High), optional location (3–100). The complaint is routed to the category's department and gets reference `CMP-YYYY-NNNNNN`. | US-CMP-001 | M | D |
| FR-CMP-02 | A student shall have at most 5 open complaints. | US-CMP-001 | M | D |
| FR-CMP-03 | Up to 3 attachments (JPG, PNG, PDF; ≤ 5 MB each) shall be accepted. File content must match its type. Downloads are permitted only to users who can see the complaint. | US-CMP-002 | M | D |
| FR-CMP-04 | A student shall list own complaints by status (All/Open/Waiting for you/Closed), search them, and view details with timeline, comments, deadline progress and resolution. | US-CMP-003 | M | D |
| FR-CMP-05 | The department head (or admin) shall assign a new complaint to active staff of the department, reassign to a different person, or reject with a 10–500 character reason. | US-CMP-004 | M | D |
| FR-CMP-06 | Only the assignee shall start work, put on hold (reason 10–500), resume and resolve (note 20–1000). | US-CMP-005 | M | D |
| FR-CMP-07 | Any status change not allowed by the state machine (section 5.2) shall be refused with HTTP 409 `INVALID_TRANSITION`. | US-CMP-005 | M | D |
| FR-CMP-08 | The student shall confirm and close a resolved complaint with an optional rating (1–5) and feedback (≤ 500). They may instead reopen it within 7 days with a reason, at most twice, or withdraw it before assignment. | US-CMP-006 | M | D |
| FR-CMP-09 | Resolved complaints not confirmed within 3 days shall close automatically. | US-CMP-006 | S | D |
| FR-CMP-10 | Participants shall comment (2–1000 chars). Staff may add internal notes, which are never shown to students. | US-CMP-007 | S | D |
| FR-CMP-11 | Harassment complaints shall always be confidential: visible only to the assignee, the department head and admins. Anonymous complaints shall hide the student's name from staff. Accounts/Fees complaints cannot be anonymous. | US-CMP-008 | M | D |
| FR-CMP-12 | Deadlines shall be computed in business hours (Critical: 24×7). The system shall warn at 80%, escalate to the department head at 100%, and to admins at 150%. On-hold and resolved time does not count. | US-CMP-009 | M | D |
| FR-CMP-13 | Staff, heads and admins shall filter the complaint list by status, priority and category, sort by date or deadline, and search by reference or title. | US-CMP-010 | S | D |
| FR-CMP-14 | The API shall offer list, create (201 + Location), detail, transition, comments and suggestion endpoints with the standard error body. | US-CMP-011 | S | D |
| FR-CMP-15 | Every status change shall be recorded in the complaint history and the audit log, and shall notify the people involved. | US-CMP-005 | M | D |

### 4.3 AI assistance (Epic EP-AI)

| ID | Requirement | Story | Pri | Status |
|---|---|---|---|---|
| FR-AI-01 | While a student types, the system shall suggest a category and priority. It gives no category suggestion below 60% confidence and never suggests Critical. | US-AI-001 | S | D |
| FR-AI-02 | AI failure shall never block submitting a complaint. | US-AI-001 | M | D |
| FR-AI-03 | The system shall warn when a new complaint is ≥ 0.85 similar to the same student's open complaint from the last 7 days. The student may confirm it is different. | US-AI-002 | S | D |
| FR-AI-04 | Every AI prediction shall be stored with input hash, output, model version, latency and acceptance. Confidential complaints are not sent to the model. | US-AI-003 | S | D |

### 4.4 Notifications (Epic EP-NOT)

| ID | Requirement | Story | Pri | Status |
|---|---|---|---|---|
| FR-NOT-01 | Users shall receive in-app notifications (unread count, mark one or all read) and e-mails for account and complaint events. | US-NOT-001 | M | D |
| FR-NOT-02 | Users shall choose per event whether to receive e-mail. Security e-mails cannot be turned off. | US-NOT-002 | C | P |

### 4.5 Appointments (Epic EP-APT, planned Sprint 3)

| ID | Requirement | Story | Pri | Status |
|---|---|---|---|---|
| FR-APT-01 | Staff shall publish availability in 15/20/30/45-minute slots within business hours, excluding lunch (13–14) and holidays. | US-APT-001 | M | P |
| FR-APT-02 | Students shall book 2 hours to 14 days ahead, at most 1 per office per day and 3 upcoming in total. Concurrent booking of one slot shall succeed for exactly one user (others get 409). | US-APT-002 | M | P |
| FR-APT-03 | Students shall cancel until 1 hour before, and reschedule until 2 hours before (at most twice). | US-APT-003 | M | P |
| FR-APT-04 | A waitlist of up to 10 per office per day shall offer a freed slot to the first person, who has 30 minutes to confirm. | US-APT-004 | S | P |
| FR-APT-05 | Staff shall mark attendance. 3 no-shows in 30 days blocks booking for 7 days. | US-APT-005 | S | P |
| FR-APT-06 | Reminders shall be sent 24 hours and 1 hour before. | US-APT-006 | S | P |

### 4.6 Administration and analytics (Epic EP-ADM, planned Sprint 4)

| ID | Requirement | Story | Pri | Status |
|---|---|---|---|---|
| FR-ADM-01 | Admins shall see analytics: open by status, average resolution time, deadline compliance, by category and department, weekly trend, ratings, appointment outcomes, staff workload. | US-ADM-001 | S | P |
| FR-ADM-02 | Admins shall create, edit, activate and deactivate users, departments and categories. Role changes are audited. | US-ADM-002 | M | P |
| FR-ADM-03 | Admins shall maintain SLA rules and holidays; changes apply to new complaints and are audited. | US-ADM-003 | S | P |
| FR-ADM-04 | Admins shall search and export the append-only audit log. | US-ADM-004 | S | P |

---

## 5. Business rules

### 5.1 Complaint deadlines

| Priority | First response | Resolution | Clock |
|---|---|---|---|
| Critical | 2 h | 24 h | 24×7 |
| High | 8 h | 48 h | business hours |
| Medium | 24 h | 40 h (5 working days) | business hours |
| Low | 48 h | 80 h (10 working days) | business hours |

### 5.2 Complaint state machine (BR-WF)

```mermaid
stateDiagram-v2
    [*] --> SUBMITTED: student submits
    SUBMITTED --> ASSIGNED: head/admin assigns
    ASSIGNED --> ASSIGNED: reassign
    SUBMITTED --> REJECTED: head/admin rejects (reason)
    SUBMITTED --> CLOSED: student withdraws
    ASSIGNED --> IN_PROGRESS: start
    IN_PROGRESS --> ON_HOLD: hold
    ON_HOLD --> IN_PROGRESS: resume
    IN_PROGRESS --> RESOLVED: assignee (resolution note)
    RESOLVED --> CLOSED: student confirms / auto after 3 days
    RESOLVED --> REOPENED: student within 7 days, max 2
    REOPENED --> IN_PROGRESS: assignee
    CLOSED --> [*]
    REJECTED --> [*]
```

Every other move returns HTTP 409 `INVALID_TRANSITION`. The state-machine tests cover all 53 illegal moves (TC-WF-001).

---

## 6. Non-functional requirements

| ID | Quality (ISO 25010) | Requirement | Verification | Result |
|---|---|---|---|---|
| NFR-PERF-01 | Performance | p95 response ≤ 800 ms and failures ≤ 1% for 8 concurrent users on reference hardware | Locust gate | **p95 100 ms, 0% failures** |
| NFR-SEC-01 | Security | OWASP Top 10 controls: CSP, X-Frame-Options DENY, nosniff, CSRF, HttpOnly/SameSite cookies, Argon2, JWT signature, rate limits (login 10/min), no IDOR, no mass assignment, escaped output, audit with IP | 16 security tests (TC-SEC-001…012), Bandit, detect-secrets | All pass |
| NFR-SEC-02 | Security | API never returns 5xx for malformed input | schemathesis fuzzing | 1,953 requests, 0 server errors |
| NFR-ACC-01 | Accessibility | WCAG 2.1 AA: no critical or serious axe violations on key pages | axe-core on 10 pages | Pass (1 issue found and fixed) |
| NFR-COMP-01 | Compatibility | Browser flows work in Chromium, Firefox and WebKit | Playwright cross-browser | 42/42 |
| NFR-REL-01 | Reliability | E-mails retried 3 times; background SLA sweep every 5 minutes; no flaky tests tolerated | Celery config, reruns in CI | Met |
| NFR-MAIN-01 | Maintainability | Code coverage ≥ 80%; Ruff clean; layered architecture | CI gate | 90.5% |
| NFR-USE-01 | Usability | Inline field errors, error summary, colour plus text for status, keyboard operable | Playwright and axe | Met |
| NFR-PRIV-01 | Privacy | Confidential/anonymous rules (FR-CMP-11); data export; secrets only in environment variables | Tests, detect-secrets | Met |

---

## 7. Data requirements

The main entities are:
- **User** (role, department, verification and lock fields)
- **Department**, **Category**, **SLARule**, **Holiday**
- **Complaint** (status, deadlines, assignee, confidentiality)
- **ComplaintStatusHistory**, **ComplaintComment**, **ComplaintAttachment**, **ComplaintFeedback**
- **AIPrediction**, **Notification**, **EmailLog**, **AuditLog** (append-only)

Primary keys are UUIDs. Times are stored in UTC and shown in Asia/Karachi. See the ERD in `docs/SDS.md` §4.

Data retention: the audit log is never edited. Deactivated accounts keep their complaints for
reporting, and the student's identity follows the anonymity rules.

---

## 8. Use cases

```mermaid
flowchart LR
    S([Student]) --- UC1((Register / verify / log in))
    S --- UC2((Submit complaint))
    S --- UC3((Track, comment))
    S --- UC4((Confirm & rate / reopen / withdraw))
    S -.planned.- UC9((Book appointment))
    DH([Dept head]) --- UC5((Assign / reassign / reject))
    ST([Staff]) --- UC6((Start / hold / resolve))
    ST --- UC3
    A([Admin]) --- UC7((Manage users & rules))
    A --- UC8((View analytics))
    SYS([Scheduler]) --- UC10((SLA sweep & auto-close))
    UC2 -. include .-> AI((AI suggestion & duplicate check))
```

**UC2 – Submit complaint (main flow).**
1. The student opens *New complaint* and types a title and description.
2. The system shows an AI category and priority suggestion; the student may accept it.
3. The student picks a category and priority, and optionally adds location and attachments.
4. The student submits.
5. The system validates the rules (FR-CMP-01…03, FR-CMP-11, FR-AI-03), creates the complaint with a reference and deadlines, records history, and notifies the student and the department head.

**Alternative flows:**
- **Validation error**: inline messages are shown and nothing is saved.
- **Duplicate suspected**: a warning is shown and the student confirms it is different.
- **Limit reached**: a 422 message is shown.

**UC5 – Assign complaint.**
1. The head opens the queue, filtered to *Waiting to be assigned*, and opens a complaint.
2. The head chooses a staff member; the least busy are listed first.
3. The system sets the assignee and first-response time, records history and audit, and notifies the student and the assignee.

**Alternative flow:** an inactive or other-department assignee is refused.

The appointment use cases are specified in section 4.5 and are planned for Sprint 3.

---

## 9. Traceability

| Requirement group | Stories (Jira) | Test cases (catalogue) | Automated tests |
|---|---|---|---|
| FR-AUTH-01…09 | US-AUTH-001…007 (CC-9…15) | TC-AUTH-*, TC-SEC-*, AI cases `tests/test_cases/ai/ep-auth.yaml` | `tests/unit/test_validators.py`, `test_account_services.py`, `test_web_views.py`, `tests/api/test_auth_api.py`, `tests/e2e/specs/test_login.py`, `test_register_and_reset.py` |
| FR-CMP-01…15 | US-CMP-001…011 (CC-18…28) | TC-CMP-*, TC-WF-*, TC-CUI-*, TC-CAPI-*, TC-CE2E-*, `ai/ep-cmp.yaml` | `test_complaint_services.py`, `test_complaint_transitions.py`, `test_complaint_views.py`, `test_complaints_api.py`, `test_complaints.py` |
| FR-AI-01…04 | US-AI-001…003 (CC-29…31) | TC-AI-*, TC-CMP-015/023/024 | `test_ai.py`, `test_complaint_services.py` |
| FR-NOT-01 | US-NOT-001 (CC-16) | TC-CMP-022, TC-WF-004 | notification assertions in service tests |
| NFR-* | US-QA-006 (CC-48) | TC-SEC-*, TC-ACC-*, performance, fuzz, cross-browser | `tests/security`, `tests/e2e/specs/test_accessibility.py`, `tests/performance` |

The full matrix, one row per acceptance criterion, is generated by `python -m qa.dashboard` into
`reports/rtm.csv`.
