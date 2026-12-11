# CampusCare — Smart Campus Service Portal

Complaints with deadlines, campus appointment booking, notifications and analytics.
Python 3.13 · Django 5.2 LTS · DRF · PostgreSQL 18 · Celery + Redis · Bootstrap 5 · Playwright + pytest + Allure.

**Status:** Sprint 0 (foundation) + Sprint 1 (accounts, roles, notifications) — see `planning/project-state.md`.

## First-time setup (Windows, PowerShell, from this folder)

```powershell
powershell -ExecutionPolicy Bypass -File scripts\setup.ps1   # venv, pinned deps, Playwright browsers, .env
notepad .env                                                 # set DJANGO_SECRET_KEY (any long random text)
scripts\start-infra.bat                                      # PostgreSQL, Redis, Mailpit in Docker
.\.venv\Scripts\Activate.ps1
cd src
python manage.py makemigrations accounts administration notifications core
python manage.py migrate
python manage.py seed_demo
python manage.py runserver
```

Open http://localhost:8000 and log in with a seeded account (password = `DEMO_PASSWORD` in `.env`, default `Campus#2026`):

| Role | Email |
| --- | --- |
| Student | student1@campus.edu.pk |
| Staff | staff.it1@campus.edu.pk |
| Department head | dh.it@campus.edu.pk |
| Admin | admin@campus.edu.pk (also opens /django-admin/) |

Emails (verification, password reset) appear in **Mailpit**: http://localhost:8025.
For emails to send, also run `scripts\start-worker.bat` (Celery, `--pool=solo` on Windows),
or set `CELERY_TASK_ALWAYS_EAGER=True` in `.env` to send them inside the request while developing.

## Useful URLs

| What | URL |
| --- | --- |
| App | http://localhost:8000 |
| Health check | http://localhost:8000/health/ |
| API docs (Swagger) | http://localhost:8000/api/docs/ |
| Django admin | http://localhost:8000/django-admin/ |
| Mailpit | http://localhost:8025 |

## Tests and Allure

```powershell
.\.venv\Scripts\Activate.ps1
pytest -m "not e2e" -n auto --cov=src          # unit + integration + API (fast)
pytest -m e2e --browser chromium                # Playwright POM tests (start their own live server)
pytest -m smoke --browser chromium              # smoke suite
scripts\report.bat                              # build and open the Allure report
```

Tests use an in-memory SQLite database by default; set `TEST_DATABASE_URL` to run them on PostgreSQL (CI does).
Every test carries markers (`unit/api/e2e`, module, `p1..p4`, `tc("TC-...")`) — see `pyproject.toml`.

## Project layout

```
src/campuscare/        settings (base/dev/test/prod), urls, celery
src/apps/core/         shared models, middleware (request id, CSP), error format, health, navigation
src/apps/accounts/     users, roles, registration, verification, login + lockout, reset, profile, API
src/apps/administration/ departments, categories, offices, deadline rules, holidays, audit log
src/apps/notifications/  in-app notifications, email via Celery
tests/unit|api|e2e/    pytest, Playwright Page Object Model (tests/e2e/pages), test case YAML
```

## Rules for contributors (and AI agents)

Read `.github/copilot-instructions.md`. Business rules only in `services.py`; `data-testid` on every
interactive element; no secrets in Git; conventional commits with the Jira key (`feat(accounts): ... CC-12`).
