"""Complaint pages: rendering, access control, form posts and confidentiality (Art. 2.3, 7.3, 8.3)."""

import allure
import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.urls import reverse

from apps.complaints import services
from apps.complaints.models import Complaint, ComplaintComment, Status

pytestmark = [
    pytest.mark.integration,
    pytest.mark.complaints,
    allure.epic("Complaints"),
    allure.feature("Complaint pages"),
]


def _form(categories, **extra):
    return {
        "title": "Wi-Fi keeps dropping in library",
        "description": "The library Wi-Fi disconnects every few minutes on the second floor since Monday.",
        "category": str(categories["IT"].pk),
        "priority": "MEDIUM",
        "location": "",
        "other_label": "",
        **extra,
    }


@pytest.mark.tc("TC-CUI-001")
@pytest.mark.p1
def test_submit_form_redirects_to_detail(client, student, categories, dh_it):
    client.force_login(student)
    resp = client.post(reverse("complaints:new"), _form(categories))
    c = Complaint.objects.get()
    assert resp.status_code == 302
    assert resp["Location"] == reverse("complaints:detail", args=[c.pk])
    page = client.get(resp["Location"]).content.decode()
    assert c.reference_no in page
    assert "Submitted" in page


@pytest.mark.tc("TC-CUI-002")
def test_submit_form_shows_field_errors(client, student, categories):
    client.force_login(student)
    resp = client.post(reverse("complaints:new"), _form(categories, title="short"))
    assert resp.status_code == 200
    assert 'data-testid="title-error"' in resp.content.decode()
    assert Complaint.objects.count() == 0


@pytest.mark.tc("TC-CUI-003")
@pytest.mark.ai
def test_duplicate_warning_then_confirm(client, student, categories):
    client.force_login(student)
    client.post(reverse("complaints:new"), _form(categories))
    resp = client.post(reverse("complaints:new"), _form(categories))
    assert 'data-testid="complaint-duplicate-warning"' in resp.content.decode()
    resp = client.post(reverse("complaints:new"), _form(categories, confirm_duplicate="on"))
    assert resp.status_code == 302
    assert Complaint.objects.count() == 2


@pytest.mark.tc("TC-CUI-004")
def test_upload_through_form(client, student, categories):
    client.force_login(student)
    data = _form(categories)
    data["attachments"] = [
        SimpleUploadedFile("photo.png", b"\x89PNG\r\n\x1a\n" + b"0" * 50, content_type="image/png")
    ]
    assert client.post(reverse("complaints:new"), data).status_code == 302
    c = Complaint.objects.get()
    a = c.attachments.get()
    resp = client.get(reverse("complaints:attachment", args=[c.pk, a.pk]))
    assert resp.status_code == 200
    assert "attachment" in resp["Content-Disposition"]


@pytest.mark.tc("TC-CUI-005")
@pytest.mark.rbac
@pytest.mark.parametrize(
    ("fixture", "url_name", "status"),
    [
        ("student", "complaints:queue", 403),
        ("staff_user", "complaints:new", 403),
        ("staff_user", "complaints:mine", 403),
        ("student", "complaints:mine", 200),
        ("staff_user", "complaints:queue", 200),
        ("dh_it", "complaints:queue", 200),
        ("admin_user", "complaints:queue", 200),
    ],
)
def test_page_access_by_role(client, request, categories, fixture, url_name, status):
    client.force_login(request.getfixturevalue(fixture))
    assert client.get(reverse(url_name)).status_code == status


@pytest.mark.tc("TC-CUI-006")
@pytest.mark.rbac
@pytest.mark.security
def test_detail_hidden_from_other_students(client, submitted, student2):
    client.force_login(student2)
    assert client.get(reverse("complaints:detail", args=[submitted.pk])).status_code == 404


@pytest.mark.tc("TC-CUI-007")
@pytest.mark.security
def test_confidential_hidden_from_unassigned_staff(
    client, make_complaint, categories, staff_user, dh_it
):
    categories["IT"].always_confidential = True
    categories["IT"].save()
    c = make_complaint(category="IT")
    client.force_login(staff_user)
    assert client.get(reverse("complaints:detail", args=[c.pk])).status_code == 404
    client.force_login(dh_it)
    assert client.get(reverse("complaints:detail", args=[c.pk])).status_code == 200


@pytest.mark.tc("TC-CUI-008")
@pytest.mark.security
def test_anonymous_complaint_hides_student_name(client, make_complaint, dh_it, admin_user):
    c = make_complaint(is_anonymous=True)
    client.force_login(dh_it)
    page = client.get(reverse("complaints:detail", args=[c.pk])).content.decode()
    assert "Anonymous student" in page
    assert "Ayesha Khan" not in page
    client.force_login(admin_user)
    assert "Ayesha Khan" in client.get(reverse("complaints:detail", args=[c.pk])).content.decode()


@pytest.mark.tc("TC-CUI-009")
@pytest.mark.p1
def test_status_buttons_follow_the_workflow(client, submitted, dh_it, staff_user):
    client.force_login(dh_it)
    page = client.get(reverse("complaints:detail", args=[submitted.pk])).content.decode()
    assert 'data-testid="action-assign-btn"' in page
    assert 'data-testid="action-reject-btn"' in page
    resp = client.post(
        reverse("complaints:status", args=[submitted.pk]),
        {"to_status": "ASSIGNED", "assignee": str(staff_user.pk)},
    )
    assert resp.status_code == 302
    submitted.refresh_from_db()
    assert submitted.status == Status.ASSIGNED


@pytest.mark.tc("TC-CUI-010")
def test_illegal_status_post_shows_error(client, submitted, student):
    client.force_login(student)
    resp = client.post(
        reverse("complaints:status", args=[submitted.pk]), {"to_status": "RESOLVED"}, follow=True
    )
    assert 'data-testid="flash-error"' in resp.content.decode()
    submitted.refresh_from_db()
    assert submitted.status == Status.SUBMITTED


@pytest.mark.tc("TC-CUI-011")
def test_student_confirms_and_rates(client, resolved, student):
    client.force_login(student)
    client.post(
        reverse("complaints:status", args=[resolved.pk]),
        {"to_status": "CLOSED", "rating": "4", "feedback": "Thanks"},
    )
    resolved.refresh_from_db()
    assert resolved.status == Status.CLOSED
    assert resolved.feedback.rating == 4


@pytest.mark.tc("TC-CUI-012")
@pytest.mark.notifications
def test_comment_post_and_internal_note_visibility(client, assigned, staff_user, student):
    client.force_login(staff_user)
    client.post(
        reverse("complaints:comment", args=[assigned.pk]), {"body": "Visiting the library at 2pm."}
    )
    client.post(
        reverse("complaints:comment", args=[assigned.pk]),
        {"body": "Spare AP in store room.", "is_internal": "on"},
    )
    assert ComplaintComment.objects.filter(complaint=assigned).count() == 2
    client.force_login(student)
    page = client.get(reverse("complaints:detail", args=[assigned.pk])).content.decode()
    assert "Visiting the library at 2pm." in page
    assert "Spare AP in store room." not in page


@pytest.mark.tc("TC-CUI-013")
def test_student_internal_flag_is_ignored(client, assigned, student):
    client.force_login(student)
    client.post(
        reverse("complaints:comment", args=[assigned.pk]),
        {"body": "Any update please?", "is_internal": "on"},
    )
    assert ComplaintComment.objects.get().is_internal is False


@pytest.mark.tc("TC-CUI-014")
@pytest.mark.search
def test_topbar_search_routes_by_role(client, submitted, student, dh_it):
    client.force_login(student)
    resp = client.get(reverse("complaints:search"), {"q": submitted.reference_no})
    assert resp["Location"].startswith(reverse("complaints:mine"))
    page = client.get(resp["Location"]).content.decode()
    assert submitted.title in page
    client.force_login(dh_it)
    assert client.get(reverse("complaints:search"), {"q": "wifi"})["Location"].startswith(
        reverse("complaints:queue")
    )


@pytest.mark.tc("TC-CUI-015")
@pytest.mark.search
@pytest.mark.parametrize(
    ("query", "found"),
    [
        ("status=SUBMITTED", True),
        ("status=CLOSED", False),
        ("priority=MEDIUM", True),
        ("priority=HIGH", False),
        ("q=library", True),
        ("q=zzz", False),
    ],
)
def test_queue_filters(client, submitted, dh_it, query, found):
    client.force_login(dh_it)
    page = client.get(reverse("complaints:queue") + "?" + query).content.decode()
    assert (submitted.reference_no in page) is found


@pytest.mark.tc("TC-CUI-016")
def test_student_dashboard_counts(client, make_complaint, student):
    make_complaint()
    client.force_login(student)
    page = client.get(reverse("core:home")).content.decode()
    assert 'data-testid="kpi-open">1<' in page


@pytest.mark.tc("TC-CUI-017")
def test_staff_home_redirects_to_queue(client, staff_user):
    client.force_login(staff_user)
    assert client.get(reverse("core:home"))["Location"] == reverse("complaints:queue")


@pytest.mark.tc("TC-CUI-018")
@pytest.mark.security
def test_attachment_hidden_from_other_students(client, make_complaint, student2):
    c = make_complaint(files=[SimpleUploadedFile("a.pdf", b"%PDF-1.4 test")])
    a = c.attachments.get()
    client.force_login(student2)
    assert client.get(reverse("complaints:attachment", args=[c.pk, a.pk])).status_code == 404


@pytest.mark.tc("TC-CUI-019")
def test_resolve_via_page(client, in_progress, staff_user):
    client.force_login(staff_user)
    client.post(
        reverse("complaints:status", args=[in_progress.pk]),
        {"to_status": "RESOLVED", "note": "Replaced the faulty access point on floor two."},
    )
    in_progress.refresh_from_db()
    assert in_progress.status == Status.RESOLVED
    page = client.get(reverse("complaints:detail", args=[in_progress.pk])).content.decode()
    assert 'data-testid="resolution-note"' in page


@pytest.mark.tc("TC-CUI-020")
def test_withdraw_via_service_shows_in_list(client, submitted, student):
    services.transition(submitted, student, "CLOSED")
    client.force_login(student)
    page = client.get(reverse("complaints:mine") + "?status=CLOSED").content.decode()
    assert submitted.reference_no in page
