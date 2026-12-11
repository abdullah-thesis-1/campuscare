# Project state

| Item | Value |
| --- | --- |
| Project | CampusCare — Smart Campus Service Portal |
| Current phase | Phase 5 — Sprint implementation |
| Current sprint | Sprint 2 (Complaints) — IN_PROGRESS (code delivered, awaiting local run + review) |
| Last milestone | Sprint 1 done: 92 tests green, 83% coverage, CI green on GitHub |
| Next recommended action | Run Sprint 2 migrations, seed and tests locally; review; then Jira stories |

## Completed
- Constitution and Master Technical Prompt drafted
- UI design: 33 screens on the design canvas
- Sprint 0: repo layout, settings, Docker (Postgres 18, Redis, Mailpit), CI workflow, pre-commit, Windows scripts
- Sprint 1: custom user + roles, register, email verification (24 h, single use, 3 resends/hour),
  login with lockout (5 failures → 15 min), forgot/reset (30 min, single use), password history (last 3),
  profile, change password, data export, deactivation, audit log, notifications, JWT API, seed data
- Tests: ~75 automated cases (unit, integration, API, Playwright E2E, axe accessibility) with Allure labels
- Sprint 2: complaints app — submit (field rules, 5-open limit, duplicate warning, 3 attachments with
  type/size/magic-byte checks), 8-state workflow with role rules (409 INVALID_TRANSITION), assign/reassign,
  reject, hold/resume (SLA clock pauses), resolve, confirm + rating, reopen (7 days, max 2), withdraw,
  comments with internal notes, confidential + anonymous handling, business-hours SLA with 80/100/150 %
  escalation (Celery beat), auto-close after 3 days, local AI category/priority suggestion stored in
  AIPrediction, REST API, staff/head/admin queue with filters and search, ~220 new automated test cases

## Pending approvals
- Sprint 1 review (Gate P7) — after you run it locally
- Specifications (SRS, SDS, ERD) were skipped by request; generate them before Sprint 3 to keep the RTM complete

## Deviations to record as ADRs
- ADR-010: lockout implemented in `accounts/services.py` instead of django-axes (full control, testable, audited)
- ADR-011: E2E tests use pytest-django `live_server` (self-contained, no separate server)
- ADR-012: AI suggestions use a local keyword model (`kw-local-1.0`); it is also the fallback and the only model for confidential complaints
- ADR-013: Staff can read non-confidential complaints of their own department but only act on their own assignments

## Known risks
- Migrations are generated on first local run (`makemigrations`), then committed
- Code was written without running Django in the authoring environment; first run may surface small fixes
