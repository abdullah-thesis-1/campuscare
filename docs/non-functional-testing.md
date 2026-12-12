# Non-functional testing

| Area | Tool | Where | Target (gate) | Runs in |
|---|---|---|---|---|
| Security (OWASP Top 10) | pytest + Django test client | `tests/security/test_owasp.py` (12 cases) | all pass | CI, every push |
| Accessibility (WCAG 2.1 AA) | axe-core via Playwright | `tests/e2e/specs/test_accessibility.py` + login/register/new complaint | no critical or serious violations | CI, every push |
| Performance | Locust | `tests/performance/locustfile.py` | p95 ≤ 800 ms, failures ≤ 1 % | locally, before a release |
| API robustness (fuzzing) | schemathesis | `scripts/nfr-fuzz.ps1` against `/api/schema/` | no 5xx responses | locally, before a release |
| Compatibility | Playwright: Chromium, Firefox, WebKit | `scripts/test-crossbrowser.bat` | all browser tests pass in all 3 | locally, before a release |
| Reliability | pytest-rerunfailures + execution agent rerun | CI `--reruns 1`, `qa/agents/execution.py` | 0 flaky tests | CI |

## Security cases (OWASP 2021)

| ID | OWASP | What is checked |
|---|---|---|
| TC-SEC-001 | A05 Misconfiguration | CSP (no `unsafe-eval`, `frame-ancestors 'none'`), X-Frame-Options DENY, nosniff, Referrer-Policy, request ID |
| TC-SEC-002 | A01 Access control | CSRF token required on forms |
| TC-SEC-003 | A07 Auth failures | Session cookie HttpOnly and SameSite=Lax |
| TC-SEC-004 | A04 Insecure design | Login API rate limit returns 429 |
| TC-SEC-005 | A02 Crypto failures | Tampered JWT rejected |
| TC-SEC-006 | A02 Crypto failures | Argon2 password hashing |
| TC-SEC-007 | A03 Injection | SQL-style search input handled safely |
| TC-SEC-008 | A03 Injection | Stored XSS escaped in pages |
| TC-SEC-009 | A05 Misconfiguration | 404 page shows no technical details |
| TC-SEC-010 | A01 Access control | Other users' complaints invisible through the API (IDOR) |
| TC-SEC-011 | A01 Access control | No mass assignment (Critical priority, status, department) |
| TC-SEC-012 | A09 Logging | Status changes are audited with actor and IP address |

The Sprint 1 and 2 suites add lockout, password policy, upload type and size checks, confidential and
anonymous complaints, and role-based access tests (marker `security` and `rbac`).

## How to run the release checks

Start the app with demo data first (`scripts\start-infra.bat`, then `python manage.py runserver` in `src`).

```powershell
# Performance: 8 users for 2 minutes
locust -f tests/performance/locustfile.py --host http://localhost:8000 --headless -u 8 -r 1 -t 2m --csv reports/perf --html reports/perf.html

# API fuzzing
powershell -ExecutionPolicy Bypass -File scripts\nfr-fuzz.ps1

# Cross-browser (no server needed; tests start their own)
scripts\test-crossbrowser.bat

# Put all of it on the dashboard
python -m qa.dashboard --run-tests --jira
```

Note: the performance run uses Django's development server on a laptop, so the numbers show
relative behaviour and catch slow queries. They are not production capacity figures.
