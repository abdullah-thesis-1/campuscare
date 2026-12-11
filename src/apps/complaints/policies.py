"""Who may see what (constitution Art. 2.3 and Art. 7.3 - confidentiality and anonymity)."""

from typing import Any

from django.db.models import Q, QuerySet

from .models import Complaint, Status

STUDENT, STAFF, DEPT_HEAD, ADMIN = "STUDENT", "STAFF", "DEPT_HEAD", "ADMIN"


def visible_complaints(user: Any) -> QuerySet[Complaint]:
    qs = Complaint.objects.select_related("category", "department", "assignee", "student")
    if not user.is_authenticated:
        return qs.none()
    if user.role == ADMIN:
        return qs
    if user.role == STUDENT:
        return qs.filter(student=user)
    if user.role == DEPT_HEAD:
        return qs.filter(department_id=user.department_id)
    if user.role == STAFF:
        # Own assignments, plus non-confidential complaints of the own department (read-only).
        return qs.filter(
            Q(assignee=user) | Q(department_id=user.department_id, is_confidential=False)
        )
    return qs.none()


def can_view(user: Any, complaint: Complaint) -> bool:
    return visible_complaints(user).filter(pk=complaint.pk).exists()


def is_staff_side(user: Any) -> bool:
    return user.role in (STAFF, DEPT_HEAD, ADMIN)


def can_manage(user: Any, complaint: Complaint) -> bool:
    """Department head of the complaint's department, or an admin."""
    if user.role == ADMIN:
        return True
    return user.role == DEPT_HEAD and user.department_id == complaint.department_id


def shows_student_identity(user: Any, complaint: Complaint) -> bool:
    """Anonymous complaints hide the student from staff and department heads, not from admins."""
    if not complaint.is_anonymous:
        return True
    return user.role == ADMIN or user.pk == complaint.student_id


def student_label(user: Any, complaint: Complaint) -> str:
    if shows_student_identity(user, complaint):
        s = complaint.student
        return f"{s.full_name} ({s.student_id})" if s.student_id else s.full_name
    return "Anonymous student"


def available_actions(user: Any, complaint: Complaint) -> list[tuple[str, str]]:
    """(target status, button label) pairs the user may choose now. Drives buttons in the UI."""
    from .transitions import RULES

    return [
        (dst, rule.label)
        for (src, dst), rule in RULES.items()
        if src == complaint.status and rule.allows(user, complaint)
    ]


def can_comment(user: Any, complaint: Complaint) -> bool:
    if not can_view(user, complaint):
        return False
    if complaint.status in (Status.CLOSED, Status.REJECTED):
        return False
    if user.role == STAFF:
        return complaint.assignee_id == user.pk
    return True
