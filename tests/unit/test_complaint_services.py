"""Submitting complaints: field rules, limits, duplicates, attachments, SLA and side effects (Art. 9.2)."""

import re

import allure
import pytest
from django.core.files.uploadedfile import SimpleUploadedFile

from apps.administration.models import AuditLog
from apps.complaints import services
from apps.complaints.exceptions import (
    ComplaintValidationError,
    DuplicateSuspected,
    FileTooLarge,
    OpenLimitReached,
    TransitionNotPermitted,
    UnsupportedFileType,
)
from apps.complaints.models import AIPrediction, ComplaintStatusHistory, Status
from apps.notifications.models import Notification

pytestmark = [
    pytest.mark.unit,
    pytest.mark.complaints,
    allure.epic("Complaints"),
    allure.feature("Submit complaint"),
]

PNG = b"\x89PNG\r\n\x1a\n" + b"0" * 100
JPG = b"\xff\xd8\xff\xe0" + b"0" * 100
PDF = b"%PDF-1.7\n" + b"0" * 100


def _errors(categories, **overrides):
    data = {
        "title": "Wi-Fi keeps dropping in library",
        "description": "The library Wi-Fi disconnects every few minutes on the second floor.",
        "category": categories["IT"],
        "priority": "MEDIUM",
    }
    data.update(overrides)
    return services.field_errors(**data)


@pytest.mark.tc("TC-CMP-001")
@pytest.mark.p1
@pytest.mark.smoke
def test_submit_creates_complaint(make_complaint, student):
    c = make_complaint()
    assert c.status == Status.SUBMITTED
    assert c.student == student
    assert c.department.code == "it"
    assert re.fullmatch(r"CMP-\d{4}-\d{6}", c.reference_no)


@pytest.mark.tc("TC-CMP-002")
def test_reference_numbers_are_sequential(make_complaint):
    a = make_complaint()
    b = make_complaint(
        title="Projector in room B-204 flickers",
        description="The projector flickers all the time during lectures in B-204.",
    )
    assert int(b.reference_no[-6:]) == int(a.reference_no[-6:]) + 1


@allure.title("TC-CMP-003: Title length boundaries 9/10/100/101 (BVA)")
@pytest.mark.tc("TC-CMP-003")
@pytest.mark.parametrize(("length", "ok"), [(9, False), (10, True), (100, True), (101, False)])
def test_title_length_bva(categories, length, ok):
    assert ("title" not in _errors(categories, title="x" * length)) is ok


@allure.title("TC-CMP-004: Description length boundaries 29/30/2000/2001 (BVA)")
@pytest.mark.tc("TC-CMP-004")
@pytest.mark.parametrize(("length", "ok"), [(29, False), (30, True), (2000, True), (2001, False)])
def test_description_length_bva(categories, length, ok):
    assert ("description" not in _errors(categories, description="d" * length)) is ok


@pytest.mark.tc("TC-CMP-005")
@pytest.mark.parametrize(
    ("location", "ok"),
    [("", True), ("ab", False), ("abc", True), ("x" * 100, True), ("x" * 101, False)],
)
def test_location_optional_bva(categories, location, ok):
    assert ("location" not in _errors(categories, location=location)) is ok


@pytest.mark.tc("TC-CMP-006")
@pytest.mark.parametrize(
    ("priority", "ok"),
    [("LOW", True), ("MEDIUM", True), ("HIGH", True), ("CRITICAL", False), ("URGENT", False)],
)
def test_student_priority_range(categories, priority, ok):
    assert ("priority" not in _errors(categories, priority=priority)) is ok


@pytest.mark.tc("TC-CMP-007")
@pytest.mark.parametrize(
    ("label", "ok"),
    [("", False), ("abcd", False), ("abcde", True), ("y" * 50, True), ("y" * 51, False)],
)
def test_other_category_needs_label(categories, label, ok):
    assert (
        "other_label" not in _errors(categories, category=categories["Other"], other_label=label)
    ) is ok


@pytest.mark.tc("TC-CMP-008")
def test_fees_cannot_be_anonymous(categories):
    errors = _errors(categories, category=categories["Accounts / Fees"], is_anonymous=True)
    assert "is_anonymous" in errors


@pytest.mark.tc("TC-CMP-009")
def test_missing_category_is_an_error(categories):
    assert "category" in _errors(categories, category=None)


@pytest.mark.tc("TC-CMP-010")
@pytest.mark.p1
def test_harassment_forced_confidential(make_complaint):
    c = make_complaint(
        category="Harassment",
        title="Senior keeps bullying me",
        description="A senior has been bullying me near the hostel gate every evening.",
    )
    assert c.is_confidential is True


@pytest.mark.tc("TC-CMP-011")
def test_invalid_fields_raise_validation_error(make_complaint):
    with pytest.raises(ComplaintValidationError) as exc:
        make_complaint(title="Too short")
    assert "title" in exc.value.details


@pytest.mark.tc("TC-CMP-012")
@pytest.mark.rbac
def test_only_students_can_submit(categories, staff_user):
    with pytest.raises(TransitionNotPermitted):
        services.submit_complaint(
            staff_user,
            title="Wi-Fi keeps dropping in library",
            description="d" * 40,
            category=categories["IT"],
        )


@allure.title("TC-CMP-013: Fifth open complaint allowed, sixth refused (BVA)")
@pytest.mark.tc("TC-CMP-013")
@pytest.mark.p1
def test_open_complaint_limit(make_complaint):
    topics = ["printer", "projector", "router", "laptop", "scanner", "speaker"]
    for t in topics[:5]:
        make_complaint(
            title=f"The {t} in lab 3 is broken",
            description=f"Since last week the {t} in computer lab 3 has stopped working completely.",
            confirm_duplicate=True,
        )
    with pytest.raises(OpenLimitReached):
        make_complaint(
            title="The speaker in lab 3 is broken",
            description="Since last week the speaker in computer lab 3 has stopped working entirely.",
            confirm_duplicate=True,
        )


@pytest.mark.tc("TC-CMP-014")
def test_closed_complaints_do_not_count_toward_limit(make_complaint, student):
    from apps.complaints.models import Complaint

    for i in range(5):
        make_complaint(
            title=f"Issue number {i} in the lab",
            description=f"Distinct problem {i} " + "abcdefghij" * (i + 3),
            confirm_duplicate=True,
        )
    Complaint.objects.filter(student=student).update(status=Status.CLOSED)
    assert make_complaint(confirm_duplicate=True).status == Status.SUBMITTED


@pytest.mark.tc("TC-CMP-015")
@pytest.mark.ai
def test_duplicate_requires_confirmation(make_complaint):
    first = make_complaint()
    with pytest.raises(DuplicateSuspected) as exc:
        make_complaint()
    assert exc.value.details["reference_no"] == first.reference_no
    assert exc.value.details["similarity"] >= 0.85
    again = make_complaint(confirm_duplicate=True)
    assert AIPrediction.objects.filter(complaint=again, kind="DUPLICATE").exists()


@pytest.mark.tc("TC-CMP-016")
def test_other_students_text_is_not_a_duplicate(make_complaint, student2):
    make_complaint()
    assert make_complaint(who=student2).status == Status.SUBMITTED


@pytest.mark.tc("TC-CMP-017")
@pytest.mark.parametrize(
    ("name", "content"), [("a.png", PNG), ("b.jpg", JPG), ("c.JPEG", JPG), ("d.pdf", PDF)]
)
def test_allowed_attachments(make_complaint, name, content):
    c = make_complaint(files=[SimpleUploadedFile(name, content)])
    assert c.attachments.count() == 1


@pytest.mark.tc("TC-CMP-018")
@pytest.mark.security
@pytest.mark.parametrize(
    ("name", "content"),
    [
        ("x.exe", b"MZ" + b"0" * 50),
        ("x.gif", b"GIF89a"),
        ("fake.png", b"<script>alert(1)</script>"),
    ],
)
def test_rejected_attachments(make_complaint, name, content):
    with pytest.raises(UnsupportedFileType):
        make_complaint(files=[SimpleUploadedFile(name, content)])


@allure.title("TC-CMP-019: 5 MB allowed, 5 MB + 1 byte refused (BVA)")
@pytest.mark.tc("TC-CMP-019")
def test_attachment_size_bva(make_complaint):
    limit = services.MAX_FILE_BYTES
    ok = make_complaint(files=[SimpleUploadedFile("ok.pdf", b"%PDF" + b"0" * (limit - 4))])
    assert ok.attachments.count() == 1
    with pytest.raises(FileTooLarge):
        make_complaint(
            title="Another different issue entirely",
            description="This is a completely separate description about a printer jam.",
            files=[SimpleUploadedFile("big.pdf", b"%PDF" + b"0" * (limit - 3))],
        )


@pytest.mark.tc("TC-CMP-020")
def test_at_most_three_attachments(make_complaint):
    files = [SimpleUploadedFile(f"{i}.png", PNG) for i in range(4)]
    with pytest.raises(ComplaintValidationError):
        make_complaint(files=files)


@pytest.mark.tc("TC-CMP-021")
def test_sla_deadlines_are_set(make_complaint):
    c = make_complaint(priority="HIGH")
    assert c.first_response_due > c.created_at
    assert c.resolution_due > c.first_response_due


@pytest.mark.tc("TC-CMP-022")
@pytest.mark.notifications
def test_submit_records_history_and_notifies(submitted, student, dh_it):
    assert (
        ComplaintStatusHistory.objects.filter(
            complaint=submitted, to_status=Status.SUBMITTED
        ).count()
        == 1
    )
    assert Notification.objects.filter(user=student, kind="COMPLAINT").exists()
    assert Notification.objects.filter(user=dh_it, title__contains="New complaint").exists()


@pytest.mark.tc("TC-CMP-023")
@pytest.mark.ai
def test_ai_prediction_stored_but_not_for_confidential(make_complaint):
    normal = make_complaint()
    secret = make_complaint(
        category="Harassment",
        title="Senior keeps bullying me",
        description="A senior has been bullying me near the hostel gate every evening.",
    )
    assert AIPrediction.objects.filter(complaint=normal, kind="CATEGORY").count() == 1
    assert AIPrediction.objects.filter(complaint=secret).count() == 0


@pytest.mark.tc("TC-CMP-024")
@pytest.mark.ai
def test_record_suggestion_logs_prediction(student):
    s = services.record_suggestion(student, "Wi-Fi down", "The wifi network in hostel is down")
    assert s.category == "IT"
    assert AIPrediction.objects.filter(user=student, input_hash=s.input_hash).exists()


@pytest.mark.tc("TC-CMP-025")
def test_no_audit_entry_on_submit(make_complaint):
    make_complaint()
    assert not AuditLog.objects.filter(event="STATUS_CHANGED").exists()
