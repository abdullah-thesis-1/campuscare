"""Complaint state machine (Art. 9.3): legal moves, illegal moves, who may act, notes, reopen, SLA."""

from datetime import timedelta

import allure
import pytest
from django.utils import timezone

from apps.administration.models import AuditLog
from apps.complaints import services
from apps.complaints.exceptions import (
    ComplaintValidationError,
    InvalidTransition,
    ReopenLimitReached,
    ReopenWindowClosed,
    TransitionNotPermitted,
)
from apps.complaints.models import Complaint, ComplaintFeedback, ComplaintStatusHistory, Status
from apps.complaints.transitions import RULES
from apps.notifications.models import Notification

pytestmark = [
    pytest.mark.unit,
    pytest.mark.complaints,
    allure.epic("Complaints"),
    allure.feature("Status workflow"),
]

RESOLVE_NOTE = "Replaced the faulty access point and confirmed the signal is stable."
ALL = list(Status.values)
ILLEGAL = [(a, b) for a in ALL for b in ALL if (a, b) not in RULES]


def _force(c: Complaint, status: str) -> Complaint:
    Complaint.objects.filter(pk=c.pk).update(status=status)
    c.refresh_from_db()
    return c


@allure.title("TC-WF-001: Every pair not in the transition table returns INVALID_TRANSITION (409)")
@pytest.mark.tc("TC-WF-001")
@pytest.mark.p1
@pytest.mark.parametrize(("src", "dst"), ILLEGAL)
def test_illegal_transitions(submitted, admin_user, src, dst):
    c = _force(submitted, src)
    with pytest.raises(InvalidTransition) as exc:
        services.transition(c, admin_user, dst, note="x" * 30)
    assert exc.value.http_status == 409
    assert exc.value.code == "INVALID_TRANSITION"


@pytest.mark.tc("TC-WF-002")
@pytest.mark.p1
@pytest.mark.smoke
def test_happy_path_to_closed_with_rating(resolved, student):
    c = services.transition(resolved, student, "CLOSED", rating=5, feedback="Quick fix, thanks!")
    assert c.status == Status.CLOSED
    assert c.close_reason == "Confirmed by student"
    assert ComplaintFeedback.objects.get(complaint=c).rating == 5
    steps = list(
        ComplaintStatusHistory.objects.filter(complaint=c).values_list("to_status", flat=True)
    )
    assert steps == ["SUBMITTED", "ASSIGNED", "IN_PROGRESS", "RESOLVED", "CLOSED"]


@pytest.mark.tc("TC-WF-003")
@pytest.mark.parametrize(("rating", "ok"), [(0, False), (1, True), (5, True), (6, False)])
def test_rating_bva(resolved, student, rating, ok):
    if ok:
        assert (
            services.transition(resolved, student, "CLOSED", rating=rating).status == Status.CLOSED
        )
    else:
        with pytest.raises(ComplaintValidationError):
            services.transition(resolved, student, "CLOSED", rating=rating)


@pytest.mark.tc("TC-WF-004")
def test_assign_sets_first_response_and_notifies(assigned, staff_user, student):
    assert assigned.assignee == staff_user
    assert assigned.first_responded_at is not None
    assert Notification.objects.filter(user=staff_user, title__contains="Assigned to you").exists()
    assert Notification.objects.filter(user=student, title__contains="Assigned").exists()


@pytest.mark.tc("TC-WF-005")
@pytest.mark.rbac
@pytest.mark.parametrize("who", ["student", "staff_user", "student2"])
def test_only_head_or_admin_can_assign(submitted, staff_user, request, who):
    with pytest.raises(TransitionNotPermitted):
        services.transition(
            submitted, request.getfixturevalue(who), "ASSIGNED", assignee=staff_user
        )


@pytest.mark.tc("TC-WF-006")
@pytest.mark.rbac
def test_admin_can_assign(submitted, admin_user, staff_user2):
    assert (
        services.transition(submitted, admin_user, "ASSIGNED", assignee=staff_user2).assignee
        == staff_user2
    )


@pytest.mark.tc("TC-WF-007")
@pytest.mark.rbac
def test_head_of_other_department_cannot_assign(submitted, staff_user):
    from tests.factories import DepartmentFactory, UserFactory

    other = UserFactory(
        email="dh.hostel@campus.edu.pk",
        role="DEPT_HEAD",
        student_id=None,
        staff_id="STF-0008",
        department=DepartmentFactory(name="Hostel", code="hostel"),
    )
    with pytest.raises(TransitionNotPermitted):
        services.transition(submitted, other, "ASSIGNED", assignee=staff_user)


@pytest.mark.tc("TC-WF-008")
def test_assignee_must_be_active_staff_of_department(submitted, dh_it, admin_user, staff_user):
    with pytest.raises(ComplaintValidationError):
        services.transition(submitted, dh_it, "ASSIGNED")  # nobody chosen
    with pytest.raises(ComplaintValidationError):
        services.transition(submitted, dh_it, "ASSIGNED", assignee=admin_user)
    staff_user.is_active = False
    staff_user.save()
    with pytest.raises(ComplaintValidationError):
        services.transition(submitted, dh_it, "ASSIGNED", assignee=staff_user)


@pytest.mark.tc("TC-WF-009")
def test_reassign_needs_a_different_person(assigned, dh_it, staff_user, staff_user2):
    with pytest.raises(ComplaintValidationError):
        services.transition(assigned, dh_it, "ASSIGNED", assignee=staff_user)
    c = services.transition(assigned, dh_it, "ASSIGNED", assignee=staff_user2)
    assert c.assignee == staff_user2
    assert Notification.objects.filter(user=staff_user, title__contains="Reassigned").exists()


@pytest.mark.tc("TC-WF-010")
@pytest.mark.rbac
def test_only_assignee_moves_work(assigned, staff_user2, dh_it):
    for who in (staff_user2, dh_it):
        with pytest.raises(TransitionNotPermitted):
            services.transition(assigned, who, "IN_PROGRESS")


@allure.title("TC-WF-011: Reject reason 9/10/500/501 characters (BVA)")
@pytest.mark.tc("TC-WF-011")
@pytest.mark.parametrize(
    ("length", "ok"), [(0, False), (9, False), (10, True), (500, True), (501, False)]
)
def test_reject_reason_bva(submitted, dh_it, length, ok):
    if ok:
        c = services.transition(submitted, dh_it, "REJECTED", note="r" * length)
        assert c.status == Status.REJECTED
        assert c.close_reason == "r" * length
    else:
        with pytest.raises(ComplaintValidationError):
            services.transition(submitted, dh_it, "REJECTED", note="r" * length)


@allure.title("TC-WF-012: Resolution note 19/20/1000 characters (BVA)")
@pytest.mark.tc("TC-WF-012")
@pytest.mark.parametrize(("length", "ok"), [(19, False), (20, True), (1000, True)])
def test_resolution_note_bva(in_progress, staff_user, length, ok):
    if ok:
        c = services.transition(in_progress, staff_user, "RESOLVED", note="n" * length)
        assert c.resolved_at is not None
        assert c.resolution_note == "n" * length
    else:
        with pytest.raises(ComplaintValidationError):
            services.transition(in_progress, staff_user, "RESOLVED", note="n" * length)


@pytest.mark.tc("TC-WF-013")
def test_student_can_withdraw_before_assignment(submitted, student):
    c = services.transition(submitted, student, "CLOSED")
    assert c.close_reason == "Withdrawn"
    assert c.closed_at is not None


@pytest.mark.tc("TC-WF-014")
@pytest.mark.rbac
def test_other_student_cannot_withdraw(submitted, student2):
    with pytest.raises(TransitionNotPermitted):
        services.transition(submitted, student2, "CLOSED")


@pytest.mark.tc("TC-WF-015")
@pytest.mark.timebased
def test_on_hold_pauses_the_clock(in_progress, staff_user):
    Complaint.objects.filter(pk=in_progress.pk).update(
        priority="CRITICAL"
    )  # 24x7 makes the maths exact
    in_progress.refresh_from_db()
    held = services.transition(in_progress, staff_user, "ON_HOLD", note="Waiting for a spare part.")
    Complaint.objects.filter(pk=held.pk).update(on_hold_since=timezone.now() - timedelta(hours=3))
    before = Complaint.objects.get(pk=held.pk).resolution_due
    resumed = services.transition(held, staff_user, "IN_PROGRESS")
    assert 3 * 3600 - 5 <= resumed.paused_seconds <= 3 * 3600 + 5
    assert resumed.on_hold_since is None
    assert resumed.resolution_due != before


@pytest.mark.tc("TC-WF-016")
def test_hold_needs_reason(in_progress, staff_user):
    with pytest.raises(ComplaintValidationError):
        services.transition(in_progress, staff_user, "ON_HOLD")


@pytest.mark.tc("TC-WF-017")
@pytest.mark.p1
def test_reopen_then_work_again(resolved, student, staff_user):
    c = services.transition(resolved, student, "REOPENED", note="Wi-Fi dropped again this morning.")
    assert c.reopen_count == 1
    c = services.transition(c, staff_user, "IN_PROGRESS")
    assert c.status == Status.IN_PROGRESS


@pytest.mark.tc("TC-WF-018")
@pytest.mark.timebased
@pytest.mark.parametrize(("days", "ok"), [(6, True), (8, False)])
def test_reopen_window_seven_days(resolved, student, days, ok):
    Complaint.objects.filter(pk=resolved.pk).update(
        resolved_at=timezone.now() - timedelta(days=days)
    )
    if ok:
        assert (
            services.transition(
                resolved, student, "REOPENED", note="Still not fixed at all."
            ).status
            == Status.REOPENED
        )
    else:
        with pytest.raises(ReopenWindowClosed):
            services.transition(resolved, student, "REOPENED", note="Still not fixed at all.")


@pytest.mark.tc("TC-WF-019")
def test_third_reopen_refused(resolved, student, staff_user):
    c = resolved
    for _ in range(2):
        c = services.transition(c, student, "REOPENED", note="Still not fixed at all.")
        c = services.transition(c, staff_user, "IN_PROGRESS")
        c = services.transition(c, staff_user, "RESOLVED", note=RESOLVE_NOTE)
    with pytest.raises(ReopenLimitReached):
        services.transition(c, student, "REOPENED", note="Still not fixed at all.")


@pytest.mark.tc("TC-WF-020")
@pytest.mark.timebased
def test_auto_close_after_three_days(resolved):
    Complaint.objects.filter(pk=resolved.pk).update(resolved_at=timezone.now() - timedelta(days=4))
    assert services.auto_close_resolved() == 1
    c = Complaint.objects.get(pk=resolved.pk)
    assert c.status == Status.CLOSED
    assert "automatically" in c.close_reason
    assert ComplaintStatusHistory.objects.filter(
        complaint=c, to_status="CLOSED", actor__isnull=True
    ).exists()


@pytest.mark.tc("TC-WF-021")
def test_auto_close_leaves_recent_ones(resolved):
    assert services.auto_close_resolved() == 0


@pytest.mark.tc("TC-WF-022")
@pytest.mark.security
def test_every_transition_is_audited(resolved):
    events = AuditLog.objects.filter(event="STATUS_CHANGED", target=resolved.reference_no)
    assert events.count() == 3  # assigned, in progress, resolved


@allure.title("TC-WF-023: SLA sweep warns at 80%, escalates at 100% and 150%")
@pytest.mark.tc("TC-WF-023")
@pytest.mark.timebased
@pytest.mark.parametrize(
    ("hours", "warned", "breached", "level"),
    [(10, False, False, 0), (20, True, False, 0), (25, True, True, 1), (37, True, True, 2)],
)
def test_sla_sweep_thresholds(assigned, admin_user, hours, warned, breached, level):
    Complaint.objects.filter(pk=assigned.pk).update(priority="CRITICAL")  # 24h, round the clock
    now = Complaint.objects.get(pk=assigned.pk).created_at + timedelta(hours=hours)
    services.run_sla_sweep(now)
    c = Complaint.objects.get(pk=assigned.pk)
    assert (c.sla_warned, c.sla_breached, c.escalation_level) == (warned, breached, level)


@pytest.mark.tc("TC-WF-024")
@pytest.mark.timebased
def test_sla_sweep_is_idempotent(assigned, dh_it):
    Complaint.objects.filter(pk=assigned.pk).update(priority="CRITICAL")
    now = Complaint.objects.get(pk=assigned.pk).created_at + timedelta(hours=30)
    services.run_sla_sweep(now)
    first = Notification.objects.filter(user=dh_it).count()
    services.run_sla_sweep(now)
    assert Notification.objects.filter(user=dh_it).count() == first


@pytest.mark.tc("TC-WF-025")
def test_on_hold_complaints_skip_the_sweep(in_progress, staff_user):
    held = services.transition(in_progress, staff_user, "ON_HOLD", note="Waiting for a spare part.")
    services.run_sla_sweep(held.created_at + timedelta(days=60))
    assert Complaint.objects.get(pk=held.pk).sla_breached is False


@pytest.mark.tc("TC-WF-026")
def test_available_actions_per_role(assigned, student, staff_user, dh_it):
    from apps.complaints.policies import available_actions

    assert [a for a, _ in available_actions(staff_user, assigned)] == ["IN_PROGRESS"]
    assert [a for a, _ in available_actions(dh_it, assigned)] == ["ASSIGNED"]
    assert available_actions(student, assigned) == []
