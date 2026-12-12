# Plan 002 – Complaints

> Reverse plan, recorded after delivery.

- **App:** `complaints`.
  - **Models:** Complaint, ComplaintStatusHistory, ComplaintComment, ComplaintAttachment, ComplaintFeedback, AIPrediction, ReferenceCounter.
- **Rules:**
  - `transitions.RULES` is the state machine as data.
  - `policies.py` handles visibility, actions and anonymity.
  - `services.py` handles submit, transition, comments, SLA sweep and auto-close; field rules are shared with the form and serializer.
- **Algorithms:** `sla.py` (business-hours deadlines), `ai.py` (keyword classifier plus SequenceMatcher duplicate check).
- **Jobs:** Celery beat runs `sla_sweep` every 5 minutes and `auto_close` hourly.
- **API:** list/create, detail, transition, comments, suggest.
- **UI:** new complaint (with AI suggestion JS), my complaints, detail with action forms, queue with filters, search, dashboards with real counts.
- **Tests:**
  - services (BVA/EP/DT), 53 illegal-transition cases, SLA thresholds with fixed time, views and RBAC, API, AI;
  - Playwright full lifecycle, AI suggestion, harassment confidentiality, axe.
