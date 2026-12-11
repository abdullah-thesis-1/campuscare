"""Complaint pages. Views only handle HTTP; rules live in services.py and policies.py."""

from typing import Any
from urllib.parse import urlencode

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.paginator import Paginator
from django.db.models import Q, QuerySet
from django.http import FileResponse, Http404, HttpRequest, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.http import require_POST

from apps.accounts.models import Role, User
from apps.administration.models import Category, Priority
from apps.core.exceptions import DomainError
from apps.core.permissions import role_required

from . import policies, services
from .exceptions import DuplicateSuspected
from .forms import CommentForm, ComplaintForm
from .models import OPEN_STATUSES, Complaint, ComplaintAttachment, Status
from .transitions import rule_for

STAFF_ROLES = (Role.STAFF, Role.DEPT_HEAD, Role.ADMIN)


def _filtered(request: HttpRequest, qs: QuerySet[Complaint]) -> tuple[QuerySet[Complaint], dict]:
    status = request.GET.get("status", "")
    priority = request.GET.get("priority", "")
    category = request.GET.get("category", "")
    q = request.GET.get("q", "").strip()
    if status == "OPEN":
        qs = qs.filter(status__in=OPEN_STATUSES)
    elif status in Status.values:
        qs = qs.filter(status=status)
    if priority in Priority.values:
        qs = qs.filter(priority=priority)
    if category:
        qs = qs.filter(category__name=category)
    if q:
        qs = qs.filter(
            Q(reference_no__icontains=q) | Q(title__icontains=q) | Q(description__icontains=q)
        )
    ordering = request.GET.get("sort", "-created_at")
    if ordering.lstrip("-") not in ("created_at", "resolution_due", "priority", "status"):
        ordering = "-created_at"
    filters = {
        "status": status,
        "priority": priority,
        "category": category,
        "q": q,
        "sort": ordering,
    }
    return qs.order_by(ordering), filters


@role_required(Role.STUDENT)
def new_complaint(request: HttpRequest) -> HttpResponse:
    form = ComplaintForm(request.POST or None, request.FILES or None)
    duplicate = None
    if request.method == "POST" and form.is_valid():
        d = form.cleaned_data
        try:
            complaint = services.submit_complaint(
                request.user,  # type: ignore[arg-type]
                title=d["title"],
                description=d["description"],
                category=d["category"],
                priority=d["priority"],
                location=d["location"],
                other_label=d["other_label"],
                is_confidential=d["is_confidential"],
                is_anonymous=d["is_anonymous"],
                files=d["attachments"],
                confirm_duplicate=d["confirm_duplicate"],
            )
        except DuplicateSuspected as err:
            duplicate = err.details
            form.add_error(None, err.message)
        except DomainError as err:
            for field, msgs in (err.details or {}).items():
                if isinstance(msgs, list):
                    for m in msgs:
                        form.add_error(field if field in form.fields else None, m)
            if not form.errors:
                form.add_error(None, err.message)
        else:
            messages.success(
                request, f"Complaint {complaint.reference_no} submitted. We will keep you posted."
            )
            return redirect("complaints:detail", pk=complaint.pk)
    return render(
        request,
        "complaints/new.html",
        {
            "form": form,
            "duplicate": duplicate,
            "open_count": services.open_count(request.user),
            "max_open": services.MAX_OPEN_PER_STUDENT,
            "category_rules": {
                str(c.pk): {
                    "sub": c.needs_sub_label,
                    "confidential": c.always_confidential,
                    "anonymous": c.allow_anonymous,
                }
                for c in Category.objects.filter(is_active=True)
            },
        },
    )


@role_required(Role.STUDENT)
def my_complaints(request: HttpRequest) -> HttpResponse:
    qs, filters = _filtered(request, policies.visible_complaints(request.user))
    page = Paginator(qs, 10).get_page(request.GET.get("page"))
    return render(
        request,
        "complaints/mine.html",
        {"page": page, "filters": filters, "statuses": Status.choices},
    )


@role_required(*STAFF_ROLES)
def queue(request: HttpRequest) -> HttpResponse:
    user = request.user
    base = policies.visible_complaints(user)
    if user.role == Role.STAFF:  # type: ignore[union-attr]
        base = base.filter(assignee=user)
    qs, filters = _filtered(request, base)
    page = Paginator(qs, 15).get_page(request.GET.get("page"))
    counts = {
        "unassigned": base.filter(status=Status.SUBMITTED).count(),
        "open": base.filter(status__in=OPEN_STATUSES).count(),
        "breached": base.filter(sla_breached=True, status__in=OPEN_STATUSES).count(),
        "on_hold": base.filter(status=Status.ON_HOLD).count(),
    }
    headings = {
        Role.STAFF: "My queue",
        Role.DEPT_HEAD: f"{user.department} complaints",  # type: ignore[union-attr]
        Role.ADMIN: "All complaints",
    }
    return render(
        request,
        "complaints/queue.html",
        {
            "page": page,
            "filters": filters,
            "counts": counts,
            "heading": headings.get(user.role, "Complaints"),  # type: ignore[union-attr]
            "statuses": Status.choices,
            "priorities": Priority.choices,
            "categories": Category.objects.filter(is_active=True),
        },
    )


def _action_specs(user: Any, c: Complaint) -> list[dict[str, Any]]:
    specs = []
    for dst, label in policies.available_actions(user, c):
        rule = rule_for(c.status, dst)
        if rule is None:  # available_actions only returns known rules
            continue
        specs.append(
            {
                "to": dst,
                "label": label,
                "slug": label.lower().replace(" ", "-"),
                "note_min": rule.note_min,
                "note_max": rule.note_max,
                "needs_assignee": rule.needs_assignee,
                "rating": c.status == Status.RESOLVED and dst == Status.CLOSED,
                "danger": dst == Status.REJECTED
                or (dst == Status.CLOSED and c.status == Status.SUBMITTED)
                or dst == Status.REOPENED,
            }
        )
    return specs


@login_required
def detail(request: HttpRequest, pk: str) -> HttpResponse:
    c = get_object_or_404(policies.visible_complaints(request.user), pk=pk)
    user = request.user
    comments = c.comments.select_related("author")
    if user.role == Role.STUDENT:  # type: ignore[union-attr]
        comments = comments.filter(is_internal=False)
    actions = _action_specs(user, c)
    staff_choices: list[User] = []
    if any(a["needs_assignee"] for a in actions):
        staff_choices = list(services.assignable_staff(c))
    return render(
        request,
        "complaints/detail.html",
        {
            "c": c,
            "student_label": policies.student_label(user, c),
            "history": c.history.select_related("actor"),
            "comments": comments,
            "attachments": c.attachments.all(),
            "actions": actions,
            "staff_choices": staff_choices,
            "comment_form": CommentForm(),
            "can_comment": policies.can_comment(user, c),
            "is_staff_side": policies.is_staff_side(user),
            "sla_percent": services.sla_percent(c),
            "feedback": getattr(c, "feedback", None),
        },
    )


@login_required
@require_POST
def change_status(request: HttpRequest, pk: str) -> HttpResponse:
    c = get_object_or_404(policies.visible_complaints(request.user), pk=pk)
    assignee = None
    if request.POST.get("assignee"):
        assignee = User.objects.filter(pk=request.POST["assignee"]).first()
    rating = request.POST.get("rating") or None
    try:
        services.transition(
            c,
            request.user,
            request.POST.get("to_status", ""),
            note=request.POST.get("note", ""),
            assignee=assignee,
            rating=int(rating) if rating and rating.isdigit() else None,
            feedback=request.POST.get("feedback", ""),
            request=request,
        )
    except DomainError as err:
        detail_msgs = [
            m for msgs in (err.details or {}).values() if isinstance(msgs, list) for m in msgs
        ]
        messages.error(request, " ".join(detail_msgs) or err.message)
    else:
        c.refresh_from_db()
        messages.success(request, f"Status is now {c.get_status_display()}.")
    return redirect("complaints:detail", pk=c.pk)


@login_required
@require_POST
def add_comment(request: HttpRequest, pk: str) -> HttpResponse:
    c = get_object_or_404(policies.visible_complaints(request.user), pk=pk)
    form = CommentForm(request.POST)
    if not form.is_valid():
        messages.error(request, "Comments must be 2 to 1000 characters.")
        return redirect("complaints:detail", pk=c.pk)
    try:
        services.add_comment(
            c,
            request.user,
            form.cleaned_data["body"],
            internal=form.cleaned_data["is_internal"],  # type: ignore[arg-type]
        )
    except DomainError as err:
        messages.error(request, err.message)
    else:
        messages.success(request, "Comment added.")
    return redirect(reverse("complaints:detail", args=[c.pk]) + "#comments")


@login_required
def attachment(request: HttpRequest, pk: str, att: str) -> FileResponse:
    c = get_object_or_404(policies.visible_complaints(request.user), pk=pk)
    a = get_object_or_404(ComplaintAttachment, pk=att, complaint=c)
    try:
        handle = a.file.open("rb")
    except FileNotFoundError as err:
        raise Http404 from err
    return FileResponse(handle, as_attachment=True, filename=a.original_name)


@login_required
def search(request: HttpRequest) -> HttpResponse:
    q = request.GET.get("q", "").strip()
    target = "complaints:mine" if request.user.role == Role.STUDENT else "complaints:queue"  # type: ignore[union-attr]
    url = reverse(target)
    return redirect(f"{url}?{urlencode({'q': q})}" if q else url)
