# CampusCare - instructions for every AI session

1. Read `specs/constitution.md` and `planning/project-state.md` before doing anything.
2. Follow the CampusCare Master Technical Prompt: spec first, human approval gates, no invented business rules.
3. Python 3.13, Django 5.2 LTS, DRF, PostgreSQL 18, Celery + Redis, Bootstrap 5 templates. No other frameworks.
4. Business rules live only in `services.py`. Views/API handle HTTP only.
5. Every interactive element gets a `data-testid` (`<page>-<element>-<type>`).
6. Every test carries pytest markers (level, module, priority, `tc("TC-...")`) and Allure labels.
7. Never put secrets in code, prompts, Markdown, logs or Allure attachments.
