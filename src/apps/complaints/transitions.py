"""The complaint state machine (constitution Art. 9.3).

Every allowed (from, to) pair is listed in RULES. Anything else is INVALID_TRANSITION (HTTP 409).
"""

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from .models import Complaint, Status

Actor = Any


def _is_owner(user: Actor, c: Complaint) -> bool:
    return user.role == "STUDENT" and user.pk == c.student_id


def _is_assignee(user: Actor, c: Complaint) -> bool:
    return c.assignee_id is not None and user.pk == c.assignee_id


def _is_manager(user: Actor, c: Complaint) -> bool:
    if user.role == "ADMIN":
        return True
    return user.role == "DEPT_HEAD" and user.department_id == c.department_id


@dataclass(frozen=True)
class Rule:
    who: Callable[[Actor, Complaint], bool]
    label: str
    note_min: int = 0  # 0 = note optional
    note_max: int = 1000
    needs_assignee: bool = False

    def allows(self, user: Actor, complaint: Complaint) -> bool:
        return bool(user and getattr(user, "is_authenticated", False) and self.who(user, complaint))


S = Status
RULES: dict[tuple[str, str], Rule] = {
    (S.SUBMITTED, S.ASSIGNED): Rule(_is_manager, "Assign", needs_assignee=True),
    (S.ASSIGNED, S.ASSIGNED): Rule(_is_manager, "Reassign", needs_assignee=True),
    (S.SUBMITTED, S.REJECTED): Rule(_is_manager, "Reject", note_min=10, note_max=500),
    (S.SUBMITTED, S.CLOSED): Rule(_is_owner, "Withdraw"),
    (S.ASSIGNED, S.IN_PROGRESS): Rule(_is_assignee, "Start work"),
    (S.IN_PROGRESS, S.ON_HOLD): Rule(_is_assignee, "Put on hold", note_min=10, note_max=500),
    (S.ON_HOLD, S.IN_PROGRESS): Rule(_is_assignee, "Resume"),
    (S.IN_PROGRESS, S.RESOLVED): Rule(_is_assignee, "Mark resolved", note_min=20, note_max=1000),
    (S.RESOLVED, S.CLOSED): Rule(_is_owner, "Confirm and close"),
    (S.RESOLVED, S.REOPENED): Rule(_is_owner, "Reopen", note_min=10, note_max=500),
    (S.REOPENED, S.IN_PROGRESS): Rule(_is_assignee, "Start work again"),
}


def rule_for(from_status: str, to_status: str) -> Rule | None:
    return RULES.get((from_status, to_status))
