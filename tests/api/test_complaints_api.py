"""Complaints REST API (Art. 8.1): status codes, error body, visibility and the AI endpoint."""

import allure
import pytest
from django.urls import reverse

from apps.complaints.models import Complaint

pytestmark = [
    pytest.mark.api,
    pytest.mark.complaints,
    allure.epic("Complaints"),
    allure.feature("Complaints API"),
]


@pytest.fixture
def as_user(api_client):
    def login(user):
        api_client.force_authenticate(user=user)
        return api_client

    return login


def _payload(categories, **extra):
    return {
        "title": "Wi-Fi keeps dropping in library",
        "description": "The library Wi-Fi disconnects every few minutes on the second floor since Monday.",
        "category": str(categories["IT"].pk),
        "priority": "MEDIUM",
        **extra,
    }


@pytest.mark.tc("TC-CAPI-001")
@pytest.mark.smoke
@pytest.mark.p1
def test_create_returns_201_with_location(as_user, student, categories, dh_it):
    resp = as_user(student).post(reverse("api-complaints"), _payload(categories), format="json")
    assert resp.status_code == 201, resp.content
    body = resp.json()
    assert body["status"] == "SUBMITTED"
    assert body["reference_no"].startswith("CMP-")
    assert resp["Location"].endswith(f"/api/v1/complaints/{body['id']}/")


@pytest.mark.tc("TC-CAPI-002")
def test_create_validation_error_body(as_user, student, categories):
    resp = as_user(student).post(
        reverse("api-complaints"), _payload(categories, title="short"), format="json"
    )
    assert resp.status_code == 400
    err = resp.json()["error"]
    assert err["code"] == "VALIDATION_ERROR"
    assert "title" in err["details"]
    assert err["request_id"]


@pytest.mark.tc("TC-CAPI-003")
def test_duplicate_returns_409(as_user, student, categories):
    client = as_user(student)
    client.post(reverse("api-complaints"), _payload(categories), format="json")
    resp = client.post(reverse("api-complaints"), _payload(categories), format="json")
    assert resp.status_code == 409
    assert resp.json()["error"]["code"] == "DUPLICATE_SUSPECTED"
    resp = client.post(
        reverse("api-complaints"), _payload(categories, confirm_duplicate=True), format="json"
    )
    assert resp.status_code == 201


@pytest.mark.tc("TC-CAPI-004")
@pytest.mark.security
def test_requires_authentication(api_client, db):
    assert api_client.get(reverse("api-complaints")).status_code == 401


@pytest.mark.tc("TC-CAPI-005")
@pytest.mark.rbac
def test_list_is_scoped_to_the_viewer(as_user, submitted, student2, staff_user, dh_it, admin_user):
    url = reverse("api-complaints")
    assert as_user(student2).get(url).json()["count"] == 0
    assert as_user(staff_user).get(url).json()["count"] == 1  # same department, not confidential
    assert as_user(dh_it).get(url).json()["count"] == 1
    assert as_user(admin_user).get(url).json()["count"] == 1


@pytest.mark.tc("TC-CAPI-006")
@pytest.mark.rbac
@pytest.mark.security
def test_other_student_gets_404(as_user, submitted, student2):
    resp = as_user(student2).get(reverse("api-complaint-detail", args=[submitted.pk]))
    assert resp.status_code == 404


@pytest.mark.tc("TC-CAPI-007")
@pytest.mark.p1
def test_transition_assign_and_illegal(as_user, submitted, dh_it, staff_user):
    url = reverse("api-complaint-transition", args=[submitted.pk])
    client = as_user(dh_it)
    resp = client.post(
        url, {"to_status": "ASSIGNED", "assignee": str(staff_user.pk)}, format="json"
    )
    assert resp.status_code == 200, resp.content
    assert resp.json()["assignee"] == staff_user.full_name
    resp = client.post(url, {"to_status": "RESOLVED", "note": "x" * 30}, format="json")
    assert resp.status_code == 409
    assert resp.json()["error"]["code"] == "INVALID_TRANSITION"


@pytest.mark.tc("TC-CAPI-008")
@pytest.mark.rbac
def test_transition_forbidden_for_student(as_user, submitted, student, staff_user):
    url = reverse("api-complaint-transition", args=[submitted.pk])
    resp = as_user(student).post(
        url, {"to_status": "ASSIGNED", "assignee": str(staff_user.pk)}, format="json"
    )
    assert resp.status_code == 403
    assert resp.json()["error"]["code"] == "PERMISSION_DENIED"


@pytest.mark.tc("TC-CAPI-009")
def test_filters_and_search(as_user, make_complaint, student, dh_it):
    make_complaint()
    make_complaint(
        title="Projector in room B-204 flickers",
        description="The projector in B-204 flickers so slides cannot be read in class.",
        priority="LOW",
    )
    client = as_user(student)
    url = reverse("api-complaints")
    assert client.get(url, {"priority": "LOW"}).json()["count"] == 1
    assert client.get(url, {"search": "projector"}).json()["count"] == 1
    assert client.get(url, {"status": "OPEN"}).json()["count"] == 2
    assert client.get(url, {"ordering": "drop table"}).status_code == 200


@pytest.mark.tc("TC-CAPI-010")
def test_comments_hide_internal_notes_from_students(as_user, assigned, staff_user, student):
    url = reverse("api-complaint-comments", args=[assigned.pk])
    staff = as_user(staff_user)
    assert staff.post(url, {"body": "Checking the router today."}, format="json").status_code == 201
    assert (
        staff.post(
            url, {"body": "Router model is EOL.", "is_internal": True}, format="json"
        ).status_code
        == 201
    )
    assert len(as_user(student).get(url).json()) == 1
    assert len(as_user(staff_user).get(url).json()) == 2


@pytest.mark.tc("TC-CAPI-011")
@pytest.mark.ai
def test_suggest_endpoint(as_user, student, categories):
    resp = as_user(student).post(
        reverse("api-complaints-suggest"),
        {"title": "Wi-Fi down", "description": "The wifi network in the hostel is down again."},
        format="json",
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["category"] == "IT"
    assert body["category_id"] == str(categories["IT"].pk)
    assert body["priority"] == "MEDIUM"


@pytest.mark.tc("TC-CAPI-012")
@pytest.mark.ai
def test_suggest_with_too_little_text(as_user, student):
    resp = as_user(student).post(
        reverse("api-complaints-suggest"), {"title": "hi", "description": ""}, format="json"
    )
    assert resp.status_code == 200
    assert resp.json()["category"] is None


@pytest.mark.tc("TC-CAPI-013")
@pytest.mark.rbac
def test_staff_cannot_create(as_user, staff_user, categories):
    resp = as_user(staff_user).post(reverse("api-complaints"), _payload(categories), format="json")
    assert resp.status_code == 403
    assert Complaint.objects.count() == 0
