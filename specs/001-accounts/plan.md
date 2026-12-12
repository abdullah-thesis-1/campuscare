# Plan 001 – Accounts

> Reverse plan, recorded after delivery.

- **Apps:** `core`, `accounts`, `administration` (departments, audit), `notifications`.
- **Model:** custom `User` (e-mail login, role, department, lock fields), `PasswordHistory`, `AccountToken` (SHA-256 hashed, purpose VERIFY/RESET).
- **Services:** `register_student`, `verify_email`, `resend_verification`, `authenticate_user` (lockout), `request_password_reset`, `set_new_password`, `change_password`, `export_data`, `deactivate`.
- **Security:**
  - Argon2 hashing; validators for complexity, history and similarity.
  - Scoped throttles: login 10/min, register 5/hour.
  - CSP, X-Frame-Options, request-ID middleware.
  - Login view is non-atomic so failed-login counters persist (ADR-006).
- **API:** register, login, refresh, logout, me, password change/forgot (simplejwt).
- **UI:** login, register, verify, forgot/reset, profile, 3 dashboards, error pages.
- **Tests:** validators (EP/BVA), services, web views, API, Playwright POM (login, register, reset), axe.
