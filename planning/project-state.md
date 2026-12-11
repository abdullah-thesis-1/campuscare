# Project state

| Item | Value |
| --- | --- |
| Project | CampusCare — Smart Campus Service Portal |
| Current phase | Phase 5 — Sprint implementation |
| Current sprint | Sprint 1 (Accounts & RBAC) — IN_PROGRESS (code delivered, awaiting local run + review) |
| Last milestone | UI design approved (33 screens) |
| Next recommended action | Run setup, migrations, seed and tests locally; review; then Sprint 2 (Complaints) |

## Completed
- Constitution and Master Technical Prompt drafted
- UI design: 33 screens on the design canvas
- Sprint 0: repo layout, settings, Docker (Postgres 18, Redis, Mailpit), CI workflow, pre-commit, Windows scripts
- Sprint 1: custom user + roles, register, email verification (24 h, single use, 3 resends/hour),
  login with lockout (5 failures → 15 min), forgot/reset (30 min, single use), password history (last 3),
  profile, change password, data export, deactivation, audit log, notifications, JWT API, seed data
- Tests: ~75 automated cases (unit, integration, API, Playwright E2E, axe accessibility) with Allure labels

## Pending approvals
- Sprint 1 review (Gate P7) — after you run it locally
- Specifications (SRS, SDS, ERD) were skipped by request; generate them before Sprint 3 to keep the RTM complete

## Deviations to record as ADRs
- ADR-010: lockout implemented in `accounts/services.py` instead of django-axes (full control, testable, audited)
- ADR-011: E2E tests use pytest-django `live_server` (self-contained, no separate server)

## Known risks
- Migrations are generated on first local run (`makemigrations`), then committed
- Code was written without running Django in the authoring environment; first run may surface small fixes
