"""Complaint business logic. Views and the API call these; rules live only here (Art. 5)."""

from collections.abc import Iterable
from datetime import timedelta
from typing import Any

from django.conf import settings
from django.core.files.uploadedfile import UploadedFile
from django.db import transaction
from django.db.models import Count, Q
from django.urls import reverse
from django.utils import timezone

from apps.accounts.models import Role, User
from apps.administration.models import AuditLog, Category, Priority, SLARule
from apps.administration.services import audit
from apps.notifications.models import Notification
from apps.notifications.services import notify

from . import ai, sla
from .exceptions import (
    ComplaintValidationError,
    DuplicateSuspected,
    FileTooLarge,
    InvalidTransition,
    OpenLimitReached,
    ReopenLimitReached,
    ReopenWindowClosed,
    TransitionNotPermitted,
    UnsupportedFileType,
)
from .models import (
    OPEN_STATUSES,
    AIPrediction,
    Complaint,
    ComplaintAttachment,
    ComplaintComment,
    ComplaintFeedback,
    ComplaintStatusHistory,
    ReferenceCounter,
    Status,
)
from .policies import can_comment
from .transitions import rule_for

# Business values (Art. 9.2-9.4). Tests use these defaults.
MAX_OPEN_PER_STUDENT = 5
MAX_ATTACHMENTS = 3
MAX_FILE_BYTES = 5 * 1024 * 1024
ALLOWED_TYPES = {
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".png": "image/png",
    ".pdf": "application/pdf",
}
DUPLICATE_DAYS = 7
REOPEN_DAYS = 7
MAX_REOPENS = 2
AUTO_CLOSE_DAYS = 3
STUDENT_PRIORITIES = {Priority.LOW, Priority.MEDIUM, Priority.HIGH}
DEFAULT_SLA_HOURS = {  # used only if an SLARule row is missing
    Priority.CRITICAL: (2, 24, False),
    Priority.HIGH: (8, 48, True),
    Priority.MEDIUM: (24, 40, True),
    Priority.LOW: (48, 80, True),
}


# ---------------------------------------------------------------- field rules


def field_errors(
    *,
    title: str,
    description: str,
    category: Category | None,
    priority: str,
    location: str = "",
    other_label: str = "",
    is_anonymous: bool = False,
    allow_critical: bool = False,
) -> dict[str, list[str]]:
    """Art. 9.2 field rules. Shared by the web form, the API and the service."""
    errors: dict[str, list[str]] = {}

    def add(field: str, msg: str) -> None:
        errors.setdefault(field, []).append(msg)

    title, description = title.strip(), description.strip()
    if not 10 <= len(title) <= 100:
        add("title", "Title must be 10 to 100 characters.")
    if not 30 <= len(description) <= 2000:
        add("description", "Description must be 30 to 2000 characters.")
    if category is None or not category.is_active:
        add("category", "Choose a category.")
    elif category.needs_sub_label and not 5 <= len(other_label.strip()) <= 50:
        add("other_label", "Describe the category in 5 to 50 characters.")
    elif category is not None and is_anonymous and not category.allow_anonymous:
        add("is_anonymous", f"{category.name} complaints cannot be anonymous.")
    allowed = set(Priority.values) if allow_critical else {p.value for p in STUDENT_PRIORITIES}
    if priority not in allowed:
        add("priority", "Students can choose Low, Medium or High.")
    location = location.strip()
    if location and not 3 <= len(location) <= 100:
        add("location", "Location must be 3 to 100 characters.")
    return errors


def check_upload(f: UploadedFile) -> str:
    """Validate one attachment; returns its content type. Checks extension, size and magic bytes."""
    name = f.name or ""
    ext = name[name.rfind(".") :].lower() if "." in name else ""
    if ext not in ALLOWED_TYPES:
        raise UnsupportedFileType(details={"file": name})
    if f.size is not None and f.size > MAX_FILE_BYTES:
        raise FileTooLarge(details={"file": name})
    head = f.read(8)
    f.seek(0)
    content_type = ALLOWED_TYPES[ext]
    signatures = {
        "image/jpeg": (b"\xff\xd8\xff",),
        "image/png": (b"\x89PNG\r\n\x1a\n",),
        "application/pdf": (b"%PDF",),
    }
    if not head.startswith(signatures[content_type]):
        raise UnsupportedFileType(
            "The file content does not match its type.", details={"file": name}
        )
    return content_type


# ---------------------------------------------------------------- helpers


def next_reference(prefix: str = "CMP") -> str:
    year = timezone.localdate().year
    key = f"{prefix}-{year}"
    ReferenceCounter.objects.get_or_create(key=key)
    counter = ReferenceCounter.objects.select_for_update().get(key=key)
    counter.value += 1
    counter.save(update_fields=["value"])
    return f"{prefix}-{year}-{counter.value:06d}"


def sla_terms(priority: str) -> tuple[int, int, bool]:
    """(first response hours, resolution hours, business hours only)."""
    rule = SLARule.objects.filter(priority=priority).first()
    if rule:
        return rule.first_response_hours, rule.resolution_hours, rule.business_hours_only
    return DEFAULT_SLA_HOURS[Priority(priority)]


def _link(complaint: Complaint) -> str:
    return reverse("complaints:detail", args=[complaint.pk])


def _tell(user: Any, complaint: Complaint, title: str, body: str = "", email: bool = True) -> None:
    if user is None:
        return
    notify(
        user,
        f"{complaint.reference_no}: {title}"[:120],
        body[:500],
        kind=Notification.Kind.COMPLAINT,
        link=_link(complaint),
        email=email,
    )


def _record(
    complaint: Complaint, actor: Any, from_status: str, to_status: str, note: str = ""
) -> None:
    ComplaintStatusHistory.objects.create(
        complaint=complaint,
        from_status=from_status,
        to_status=to_status,
        actor=actor if actor is not None and getattr(actor, "pk", None) else None,
        note=note[:1000],
    )


def open_count(student: Any) -> int:
    return Complaint.objects.filter(student=student, status__in=OPEN_STATUSES).count()


def find_duplicate(student: Any, title: str, description: str) -> tuple[Complaint, float] | None:
    since = timezone.now() - timedelta(days=DUPLICATE_DAYS)
    text = f"{title} {description}"
    best: tuple[Complaint, float] | None = None
    for c in Complaint.objects.filter(
        student=student, status__in=OPEN_STATUSES, created_at__gte=since
    ):
        score = ai.similarity(text, f"{c.title} {c.description}")
        if score >= ai.DUPLICATE_THRESHOLD and (best is None or score > best[1]):
            best = (c, score)
    return best


def record_suggestion(user: Any, title: str, description: str) -> ai.Suggestion:
    """Run the AI suggestion and store it (Art. 9.7)."""
    s = ai.suggest(title, description)
    AIPrediction.objects.create(
        user=user if getattr(user, "pk", None) else None,
        kind=AIPrediction.Kind.CATEGORY,
        input_hash=s.input_hash,
        output={
            "category": s.category,
            "confidence": s.confidence,
            "priority": s.priority,
            "priority_reason": s.priority_reason,
        },
        model_version=s.model_version,
        latency_ms=s.latency_ms,
    )
    return s


# ---------------------------------------------------------------- submit


@transaction.atomic
def submit_complaint(
    student: User,
    *,
    title: str,
    description: str,
    category: Category,
    priority: str = Priority.MEDIUM,
    location: str = "",
    other_label: str = "",
    is_confidential: bool = False,
    is_anonymous: bool = False,
    files: Iterable[UploadedFile] = (),
    confirm_duplicate: bool = False,
) -> Complaint:
    if student.role != Role.STUDENT:
        raise TransitionNotPermitted("Only students can submit complaints.")
    errors = field_errors(
        title=title,
        description=description,
        category=category,
        priority=priority,
        location=location,
        other_label=other_label,
        is_anonymous=is_anonymous,
    )
    if errors:
        raise ComplaintValidationError(details=errors)
    files = list(files)
    if len(files) > MAX_ATTACHMENTS:
        raise ComplaintValidationError(
            details={"attachments": [f"Attach at most {MAX_ATTACHMENTS} files."]}
        )
    types = [check_upload(f) for f in files]

    # Lock the student row so two parallel submits cannot both pass the limit check.
    User.objects.select_for_update().filter(pk=student.pk).first()
    if open_count(student) >= MAX_OPEN_PER_STUDENT:
        raise OpenLimitReached()
    duplicate = find_duplicate(student, title, description)
    if duplicate and not confirm_duplicate:
        raise DuplicateSuspected(
            details={"reference_no": duplicate[0].reference_no, "similarity": duplicate[1]}
        )

    now = timezone.now()
    first_h, fix_h, business = sla_terms(priority)
    complaint = Complaint.objects.create(
        reference_no=next_reference("CMP"),
        student=student,
        title=title.strip(),
        description=description.strip(),
        category=category,
        other_label=other_label.strip() if category.needs_sub_label else "",
        priority=priority,
        location=location.strip(),
        is_confidential=is_confidential or category.always_confidential,
        is_anonymous=is_anonymous,
        department=category.default_department,
        first_response_due=sla.deadline(now, first_h, business_hours_only=business),
        resolution_due=sla.deadline(now, fix_h, business_hours_only=business),
    )
    for f, content_type in zip(files, types, strict=True):
        ComplaintAttachment.objects.create(
            complaint=complaint,
            file=f,
            original_name=(f.name or "file")[:150],
            size_bytes=f.size or 0,
            content_type=content_type,
        )
    _record(complaint, student, "", Status.SUBMITTED)

    if not complaint.is_confidential:
        # Confidential complaints are never sent to a remote model; ours is local but still skipped
        # so the accuracy report never mixes in confidential text.
        s = ai.suggest(title, description)
        AIPrediction.objects.create(
            complaint=complaint,
            user=student,
            kind=AIPrediction.Kind.CATEGORY,
            input_hash=s.input_hash,
            output={"category": s.category, "confidence": s.confidence, "priority": s.priority},
            model_version=s.model_version,
            latency_ms=s.latency_ms,
            accepted=(s.category == category.name) if s.category else None,
        )
    if duplicate:
        AIPrediction.objects.create(
            complaint=complaint,
            user=student,
            kind=AIPrediction.Kind.DUPLICATE,
            input_hash=ai.input_hash(title, description),
            output={"reference_no": duplicate[0].reference_no, "similarity": duplicate[1]},
            model_version=ai.MODEL_VERSION,
            accepted=False,
        )

    _tell(
        student,
        complaint,
        "Complaint received",
        f"We received your complaint '{complaint.title}'. First response due by "
        f"{timezone.localtime(complaint.first_response_due):%d %b %Y %H:%M}.",
    )
    head = complaint.department.head
    if head and head.is_active:
        _tell(head, complaint, "New complaint to assign", complaint.title, email=False)
    return complaint


# ---------------------------------------------------------------- transitions


def _check_note(rule_note_min: int, rule_note_max: int, note: str) -> None:
    n = len(note.strip())
    if rule_note_min and not rule_note_min <= n <= rule_note_max:
        raise ComplaintValidationError(
            details={"note": [f"Write {rule_note_min} to {rule_note_max} characters."]}
        )
    if n > rule_note_max:
        raise ComplaintValidationError(
            details={"note": [f"Write at most {rule_note_max} characters."]}
        )


def assignable_staff(complaint: Complaint) -> Any:
    """Active staff of the complaint's department, least busy first."""
    return (
        User.objects.filter(role=Role.STAFF, is_active=True, department=complaint.department_id)
        .annotate(
            open_load=Count(
                "assigned_complaints",
                filter=Q(assigned_complaints__status__in=OPEN_STATUSES),
            )
        )
        .order_by("open_load", "full_name")
    )


def _set_assignee(c: Complaint, assignee: User | None, now: Any) -> tuple[list[str], Any]:
    if assignee is None:
        raise ComplaintValidationError(details={"assignee": ["Choose a staff member."]})
    if not assignable_staff(c).filter(pk=assignee.pk).exists():
        raise ComplaintValidationError(
            details={"assignee": ["Choose active staff from this department."]}
        )
    if c.status == Status.ASSIGNED and assignee.pk == c.assignee_id:
        raise ComplaintValidationError(details={"assignee": ["Choose a different staff member."]})
    previous = c.assignee
    c.assignee = assignee
    fields = ["assignee"]
    if c.first_responded_at is None:
        c.first_responded_at = now
        fields.append("first_responded_at")
    return fields, previous


def _pause(c: Complaint, since: Any, now: Any) -> list[str]:
    """Add the time since *since* to paused time and move the resolution deadline (Art. 9.4)."""
    _first_h, fix_h, business = sla_terms(c.priority)
    c.paused_seconds += sla.elapsed_seconds(since, now, business_hours_only=business)
    c.resolution_due = sla.deadline(
        c.created_at, fix_h, business_hours_only=business, extra_seconds=c.paused_seconds
    )
    return ["paused_seconds", "resolution_due"]


def _reopen(c: Complaint, now: Any) -> list[str]:
    if c.reopen_count >= MAX_REOPENS:
        raise ReopenLimitReached()
    if c.resolved_at and now - c.resolved_at > timedelta(days=REOPEN_DAYS):
        raise ReopenWindowClosed()
    fields = ["reopen_count"]
    if c.resolved_at:  # time waiting in RESOLVED does not count against the team
        fields += _pause(c, c.resolved_at, now)
    c.reopen_count += 1
    return fields


def _close(c: Complaint, to_status: str, note: str, system: bool, now: Any) -> list[str]:
    c.closed_at = now
    if c.status == Status.SUBMITTED and to_status == Status.CLOSED:
        c.close_reason = "Withdrawn"
    elif to_status == Status.REJECTED:
        c.close_reason = note
    elif system:
        c.close_reason = note or f"Closed automatically after {AUTO_CLOSE_DAYS} days"
    else:
        c.close_reason = "Confirmed by student"
    return ["closed_at", "close_reason"]


def _save_feedback(c: Complaint, rating: int, feedback: str) -> None:
    if not 1 <= int(rating) <= 5:
        raise ComplaintValidationError(details={"rating": ["Rating must be 1 to 5."]})
    if len(feedback) > 500:
        raise ComplaintValidationError(
            details={"feedback": ["Feedback must be at most 500 characters."]}
        )
    ComplaintFeedback.objects.update_or_create(
        complaint=c, defaults={"rating": int(rating), "comment": feedback.strip()}
    )


def _checked_rule(c: Complaint, actor: Any, to_status: str, note: str) -> Any:
    rule = rule_for(c.status, to_status)
    if rule is None:
        raise InvalidTransition(details={"from_status": c.status, "to_status": to_status})
    if actor is not None:
        if not rule.allows(actor, c):
            raise TransitionNotPermitted()
        _check_note(rule.note_min, rule.note_max, note)
    return rule


@transaction.atomic
def transition(
    complaint: Complaint,
    actor: Any,
    to_status: str,
    *,
    note: str = "",
    assignee: User | None = None,
    rating: int | None = None,
    feedback: str = "",
    request: Any = None,
) -> Complaint:
    """Apply one state change. Raises InvalidTransition (409) or TransitionNotPermitted (403).

    actor=None means the system (scheduled jobs).
    """
    c = Complaint.objects.select_for_update().get(pk=complaint.pk)
    from_status = c.status
    note = note.strip()
    rule = _checked_rule(c, actor, to_status, note)
    now = timezone.now()
    fields = ["status", "updated_at"]
    previous = None

    if rule.needs_assignee:
        extra, previous = _set_assignee(c, assignee, now)
        fields += extra
    if from_status == Status.ON_HOLD and c.on_hold_since:
        fields += _pause(c, c.on_hold_since, now)
        c.on_hold_since = None
        fields.append("on_hold_since")
    if to_status == Status.ON_HOLD:
        c.on_hold_since = now
        fields.append("on_hold_since")
    if to_status == Status.RESOLVED:
        c.resolution_note, c.resolved_at = note, now
        fields += ["resolution_note", "resolved_at"]
    if to_status == Status.REOPENED:
        fields += _reopen(c, now)
    if to_status in (Status.CLOSED, Status.REJECTED):
        fields += _close(c, to_status, note, actor is None, now)
    if to_status == Status.CLOSED and from_status == Status.RESOLVED and rating is not None:
        _save_feedback(c, rating, feedback)

    c.status = to_status
    c.save(update_fields=list(dict.fromkeys(fields)))
    _record(c, actor, from_status, to_status, note)
    audit(
        AuditLog.Event.STATUS_CHANGED,
        actor=actor,
        actor_label="system" if actor is None else "",
        target=c.reference_no,
        details={
            "from": from_status,
            "to": to_status,
            "assignee": c.assignee.email if c.assignee else None,
        },
        request=request,
    )
    _notify_transition(c, from_status, to_status, note, previous)
    return c


def _notify_transition(
    c: Complaint, from_status: str, to_status: str, note: str, previous: Any
) -> None:
    label = Status(to_status).label
    if to_status == Status.ASSIGNED:
        _tell(c.student, c, "Assigned", f"Your complaint is now with {c.department.name}.")
        _tell(c.assignee, c, "Assigned to you", c.title)
        if previous is not None and previous != c.assignee:
            _tell(previous, c, "Reassigned to a colleague", c.title, email=False)
        return
    body = note or f"Status changed to {label}."
    if to_status == Status.CLOSED and from_status == Status.SUBMITTED:
        _tell(c.student, c, "Withdrawn", "You withdrew this complaint.")
        return
    _tell(c.student, c, label, body)
    if to_status in (Status.REOPENED, Status.CLOSED) and c.assignee:
        _tell(c.assignee, c, f"Student {label.lower()} the complaint", body, email=False)


# ---------------------------------------------------------------- comments


@transaction.atomic
def add_comment(
    complaint: Complaint, author: User, body: str, *, internal: bool = False
) -> ComplaintComment:
    body = body.strip()
    if not can_comment(author, complaint):
        raise TransitionNotPermitted("You cannot comment on this complaint.")
    if not 2 <= len(body) <= 1000:
        raise ComplaintValidationError(details={"body": ["Write 2 to 1000 characters."]})
    if internal and author.role == Role.STUDENT:
        internal = False
    comment = ComplaintComment.objects.create(
        complaint=complaint, author=author, body=body, is_internal=internal
    )
    if author.pk == complaint.student_id:
        target = complaint.assignee or complaint.department.head
        _tell(target, complaint, "New comment from student", body, email=False)
    elif not internal:
        _tell(complaint.student, complaint, "New comment", body)
    return comment


# ---------------------------------------------------------------- scheduled jobs


def sla_percent(complaint: Complaint, now: Any = None) -> int:
    """How much of the resolution window is used, ON_HOLD time excluded."""
    _first_h, fix_h, business = sla_terms(complaint.priority)
    end = now or timezone.now()
    if complaint.status == Status.ON_HOLD and complaint.on_hold_since:
        end = complaint.on_hold_since
    if complaint.status in (Status.RESOLVED, Status.CLOSED) and complaint.resolved_at:
        end = complaint.resolved_at
    used = (
        sla.elapsed_seconds(complaint.created_at, end, business_hours_only=business)
        - complaint.paused_seconds
    )
    return max(0, int(used * 100 / (fix_h * 3600)))


def run_sla_sweep(now: Any = None) -> dict[str, int]:
    """Warn at 80 %, flag + escalate to the head at 100 %, escalate to admins at 150 % (Art. 9.4)."""
    now = now or timezone.now()
    counts = {"warned": 0, "breached": 0, "escalated_admin": 0}
    active = [Status.SUBMITTED, Status.ASSIGNED, Status.IN_PROGRESS, Status.REOPENED]
    admins = list(User.objects.filter(role=Role.ADMIN, is_active=True))
    for c in Complaint.objects.filter(status__in=active).select_related("department__head"):
        rule = SLARule.objects.filter(priority=c.priority).first()
        warn_at = rule.warn_at_percent if rule else 80
        pct = sla_percent(c, now)
        first_response_late = c.status == Status.SUBMITTED and now > c.first_response_due
        changed = []
        if pct >= warn_at and not c.sla_warned:
            c.sla_warned = True
            changed.append("sla_warned")
            _tell(c.assignee or c.department.head, c, "Deadline warning", f"{pct}% of time used.")
            counts["warned"] += 1
        if (pct >= 100 or first_response_late) and not c.sla_breached:
            c.sla_breached = True
            c.escalation_level = max(c.escalation_level, 1)
            changed += ["sla_breached", "escalation_level"]
            _tell(c.department.head, c, "Deadline missed - escalated to you", c.title)
            audit(
                AuditLog.Event.STATUS_CHANGED,
                actor_label="system",
                target=c.reference_no,
                details={"escalation": 1, "sla_percent": pct},
            )
            counts["breached"] += 1
        if pct >= 150 and c.escalation_level < 2:
            c.escalation_level = 2
            changed.append("escalation_level")
            for admin in admins:
                _tell(admin, c, "Escalated to admin (150% of deadline)", c.title, email=False)
            counts["escalated_admin"] += 1
        if changed:
            c.save(update_fields=list(dict.fromkeys(changed)))
    return counts


def auto_close_resolved(now: Any = None) -> int:
    """Close complaints left RESOLVED for 3 days without the student confirming."""
    now = now or timezone.now()
    cutoff = now - timedelta(days=AUTO_CLOSE_DAYS)
    closed = 0
    for c in Complaint.objects.filter(status=Status.RESOLVED, resolved_at__lte=cutoff):
        transition(c, None, Status.CLOSED)
        closed += 1
    return closed


def site_link(complaint: Complaint) -> str:
    return settings.SITE_URL.rstrip("/") + _link(complaint)
