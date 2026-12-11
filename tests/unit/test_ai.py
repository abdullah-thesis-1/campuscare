"""Local AI model: category, confidence, priority and duplicate similarity (Art. 9.7)."""

import allure
import pytest

from apps.complaints import ai

pytestmark = [
    pytest.mark.unit,
    pytest.mark.ai,
    allure.epic("Complaints"),
    allure.feature("AI suggestions"),
]


@pytest.mark.tc("TC-AI-001")
@pytest.mark.parametrize(
    ("title", "description", "category"),
    [
        (
            "Wi-Fi not working in library",
            "The wifi connection in the library keeps dropping.",
            "IT",
        ),
        (
            "Fee challan shows wrong amount",
            "My fee challan has an extra fine I already paid.",
            "Accounts / Fees",
        ),
        (
            "Ceiling fan broken",
            "The fan in my room is broken and the light bulb is fused.",
            "Maintenance",
        ),
        (
            "Bus left early",
            "The university bus on route 4 left the pickup point early.",
            "Transport",
        ),
        ("Stale food at cafeteria", "The cafeteria served stale food at lunch today.", "Cafeteria"),
        (
            "Senior keeps bullying me",
            "A senior has been harassing and threatening me.",
            "Harassment",
        ),
        (
            "Exam result wrong",
            "My exam marks in the result are lower than the grade sheet.",
            "Academics",
        ),
    ],
)
def test_classify_known_categories(title, description, category):
    s = ai.suggest(title, description)
    assert s.category == category
    assert s.confidence >= ai.MIN_CONFIDENCE


@pytest.mark.tc("TC-AI-002")
def test_no_suggestion_below_confidence_threshold():
    s = ai.suggest(
        "Something odd", "Nothing in this text matches any known campus category at all."
    )
    assert s.category is None
    assert s.confidence < ai.MIN_CONFIDENCE


@pytest.mark.tc("TC-AI-003")
@pytest.mark.parametrize(
    ("text", "priority"),
    [
        ("The socket is sparking near my bed", "HIGH"),
        ("There is smoke coming out of the lab", "HIGH"),
        ("The printer is not working", "MEDIUM"),
        ("The website is down", "MEDIUM"),
        ("Cannot download lecture notes", "LOW"),  # 'down' inside 'download' is not urgent
        ("Please add more benches", "LOW"),
    ],
)
def test_priority_suggestion(text, priority):
    assert ai.suggest_priority("Issue", text)[0] == priority


@pytest.mark.tc("TC-AI-004")
def test_never_suggests_critical():
    assert (
        ai.suggest("Fire emergency", "Fire and smoke, people injured, gas leak, flooding").priority
        != "CRITICAL"
    )


@pytest.mark.tc("TC-AI-005")
def test_similarity_and_hash():
    assert ai.similarity("Wi-Fi down in library", "wifi down in the  library") >= 0.85
    assert ai.similarity("Wi-Fi down in library", "Fee refund not received") < 0.5
    assert ai.input_hash("A", "b  c") == ai.input_hash("a", "B c")
