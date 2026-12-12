# Plan 003 – Appointments (draft, before implementation)

- **New app:** `appointments`.
  - **Models:** ServiceOffice (exists in administration), AvailabilityRule, Slot (unique office + start), Appointment (status BOOKED/CANCELLED/ATTENDED/NO_SHOW, reschedule_count ≤ 2), WaitlistEntry, BookingBlock.
- **Concurrency:** unique constraint on the active booking per slot, plus `select_for_update` on the slot row. A race test uses threads with a PostgreSQL test database.
- **Rules in `services.py`:** generate_slots, book, cancel, reschedule, join_waitlist, offer_next, mark_attendance. Business hours come from `complaints/sla.py` (shared helper moved to `core`).
- **Jobs:** reminders (24 h and 1 h), waitlist offer expiry (every minute), no-show block check.
- **API:** `/api/v1/appointments/` (slots, book, cancel, reschedule, waitlist).
- **UI:** the 7 approved screens:
  - BookAppointment, MyAppointments, CancelReschedule, WaitlistOffer,
  - StaffAvailability, StaffSchedule, the slot picker component.
- **Tests:**
  - design first with `python -m qa.pipeline EP-APT` (Gate 2 approves the cases in `tests/test_cases/ai/ep-apt.yaml`);
  - then unit (BVA on times and limits), concurrency, API, Playwright POM, axe.
