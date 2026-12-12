# Spec 002 – Complaint management with AI assistance

> **Reverse spec.** Written after Sprint 2 from the constitution and the delivered code.

**Epics:** EP-CMP (CC-2), EP-AI (CC-3) · **Stories:** US-CMP-001…011, US-AI-001…003 · **SRS:** FR-CMP-01…15, FR-AI-01…04

## Problem
Complaints get lost in e-mail, nobody knows who owns them, and nothing tracks deadlines.

## User stories
- **Student:**
  - submits a complaint with evidence and gets an AI category suggestion (US-CMP-001/002, US-AI-001),
  - tracks it (US-CMP-003),
  - confirms, rates, reopens or withdraws it (US-CMP-006).
- **Department head:** assigns, reassigns or rejects (US-CMP-004).
- **Staff:** start, hold, resume and resolve their work (US-CMP-005).
- **All participants:** comment, and staff keep internal notes (US-CMP-007).
- **Sensitive complaints:** stay private (US-CMP-008).
- **Deadlines:** escalate (US-CMP-009); queue filters and search (US-CMP-010); REST API (US-CMP-011).
- **Duplicates:** warned (US-AI-002); predictions logged (US-AI-003).

## Acceptance criteria (key)
- **Fields and limits:**
  - title 10–100, description 30–2000, location 3–100 (optional);
  - priority Low/Medium/High (Critical staff-only);
  - at most 5 open complaints per student;
  - up to 3 files, JPG/PNG/PDF, 5 MB each, content checked.
- **Workflow:** the 8-state machine (SRS §5.2). Illegal moves return 409. Note lengths: reject and hold 10–500, resolve 20–1000, reopen 10–500.
- **Reopen and close:** reopen within 7 days, at most twice; auto-close 3 days after resolution; rating 1–5.
- **Privacy:** Harassment is always confidential; anonymous hides the student from staff; Fees cannot be anonymous.
- **Deadlines:** business hours (Critical 24×7); warn 80%, head 100%, admin 150%; on-hold time excluded.
- **AI:** suggestion confidence ≥ 0.6, never Critical, failure never blocks; duplicate threshold 0.85 over 7 days.

## Clarifications recorded
- Staff may *read* non-confidential complaints of their department but act only on their own assignments (decision recorded in planning/project-state.md).
- Time waiting for the student (RESOLVED to REOPENED) does not count against the SLA.
