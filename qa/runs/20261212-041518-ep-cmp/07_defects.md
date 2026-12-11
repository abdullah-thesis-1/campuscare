# Defect drafts

Approve, edit or delete each draft at Gate 3.

## DEF-20261212-041518-01 [S2] TC-CMP-013: Fifth open complaint allowed, sixth refused (BVA) - Failed: DID NOT RAISE OpenLimitReached
- Story: US-CMP-001 | Test cases: TC-CMP-013 | Category: PRODUCT_BUG
- Steps:
  1. Use exactly 5 open complaints per student
  2. Run: pytest "tests/unit/test_complaint_services.py::test_open_complaint_limit"
- Expected: Accepted
- Actual: Failed: DID NOT RAISE OpenLimitReached
- Evidence: tests/unit/test_complaint_services.py::test_open_complaint_limit
