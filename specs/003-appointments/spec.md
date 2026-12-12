# Spec 003 – Appointment booking

> **Forward spec.** Written before implementation (Sprint 3). Status: **Specified, awaiting Clarify (Gate 1).**

**Epic:** EP-APT (CC-5) · **Stories:** US-APT-001…006 (CC-32…37) · **SRS:** FR-APT-01…06

## Problem
Students queue outside service offices (Accounts, Exams, Hostel, IT) without knowing when staff are free.

## User stories
- US-APT-001: As staff, I publish availability slots, so students can book me.
- US-APT-002: As a student, I book a free slot with a service office, so I don't wait in a queue.
- US-APT-003: As a student, I cancel or reschedule, so the slot is freed for others.
- US-APT-004: As a student, I join a waitlist, so I get a slot when someone cancels.
- US-APT-005: As staff, I see my day and mark attendance, so no-shows are tracked.
- US-APT-006: As a student, I get reminders, so I don't forget.

## Acceptance criteria
- **Slots:**
  - lengths 15/20/30/45 minutes per office;
  - Mon–Fri 09:00–17:00, excluding 13:00–14:00 lunch and holidays.
- **Booking:**
  - from 2 hours to 14 days ahead;
  - purpose 10–300 characters;
  - at most 1 per office per day and 3 upcoming in total;
  - concurrent booking of the same slot: exactly one succeeds, the rest get 409 `SLOT_TAKEN`.
- **Cancel and reschedule:** cancel until 1 hour before start; reschedule until 2 hours before, at most twice.
- **Waitlist:** at most 10 per office per day; the first in line is offered a freed slot and has 30 minutes to confirm, otherwise it passes to the next.
- **Attendance:**
  - staff mark Attended or No-show up to 30 minutes after the start;
  - staff may cancel with a reason (10–300), and the student is notified;
  - 3 no-shows in 30 days blocks booking for 7 days.
- **Reminders:** e-mail and in-app reminders 24 hours and 1 hour before.

## Open questions (for Clarify / Gate 1)
1. Can a student book with a specific staff member, or only with the office?
2. Do holidays added after booking cancel existing appointments automatically?
3. Are appointment reference numbers needed (e.g. `APT-YYYY-NNNNNN`)?
4. Can department heads override the 3-upcoming limit?
