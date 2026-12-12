# Spec 001 – Accounts and role-based access

> **Reverse spec.** Written after Sprint 1 from the constitution and the delivered code.

**Epic:** EP-AUTH (CC-1) · **Stories:** US-AUTH-001…007, US-NOT-001, US-OPS-001 · **SRS:** FR-AUTH-01…09, FR-NOT-01

## Problem
Students and staff need a safe, verified identity on campus so that complaints and appointments
reach the right people and private data stays private.

## User stories
- As a student, I register with my campus e-mail and student ID (US-AUTH-001).
- I verify my e-mail before first login (US-AUTH-002).
- I log in and land on my role's dashboard (US-AUTH-003).
- My account locks after repeated wrong passwords (US-AUTH-004).
- I can reset a forgotten password (US-AUTH-005).
- I manage my profile, export my data and deactivate (US-AUTH-006).
- Each role sees only its pages and data (US-AUTH-007).
- I get in-app and e-mail notifications (US-NOT-001).

## Acceptance criteria (key)
- E-mail ends with the campus domain and is unique (case-insensitive).
- Student ID format `22BSCS-0456`.
- Password 8–64 characters with upper, lower, digit and symbol; not similar to user details; not one of the last 3.
- Verification link: single use, 24 hours, resend at most 3 per hour.
- Lock for 15 minutes after 5 failures, with a warning after 3; audited.
- Reset link: single use, 30 minutes. Same response for unknown e-mails.
- Session: 30 minutes idle, or 14 days with Remember me. JWT with refresh blacklist for the API.
- Wrong role gets 403; other users' objects return 404.

## Out of scope
Single sign-on and multi-factor authentication (future work).
