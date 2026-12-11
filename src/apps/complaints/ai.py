"""AI helpers for complaints (constitution Art. 9.7).

The local model is a transparent keyword classifier. It always works offline, so it is also the
fallback model and the only model used for confidential complaints. A hosted LLM can be added
later behind `suggest()` without changing callers.
"""

import hashlib
import re
import time
from dataclasses import dataclass
from difflib import SequenceMatcher

MODEL_VERSION = "kw-local-1.0"
MIN_CONFIDENCE = 0.6  # below this no category suggestion is shown
DUPLICATE_THRESHOLD = 0.85

# Category name -> weighted keywords. Names match the seeded Category rows.
CATEGORY_KEYWORDS: dict[str, dict[str, int]] = {
    "IT": {
        "wifi": 3,
        "wi-fi": 3,
        "internet": 3,
        "network": 2,
        "lms": 3,
        "portal": 2,
        "login": 2,
        "account": 1,
        "email": 1,
        "computer": 2,
        "laptop": 2,
        "printer": 2,
        "projector": 2,
        "software": 2,
        "lab": 1,
        "router": 3,
        "slow": 1,
        "connection": 2,
    },
    "Hostel": {
        "hostel": 3,
        "room": 1,
        "roommate": 3,
        "warden": 3,
        "mess": 2,
        "bed": 2,
        "dorm": 3,
        "curfew": 3,
        "laundry": 2,
        "block": 1,
    },
    "Maintenance": {
        "fan": 3,
        "light": 2,
        "bulb": 3,
        "leak": 3,
        "leaking": 3,
        "water": 2,
        "tap": 3,
        "plumbing": 3,
        "ac": 2,
        "air conditioner": 3,
        "door": 2,
        "window": 2,
        "broken": 2,
        "socket": 3,
        "wiring": 3,
        "switch": 2,
        "spark": 3,
        "sparking": 3,
        "electric": 2,
        "power": 2,
        "toilet": 3,
        "washroom": 3,
    },
    "Academics": {
        "exam": 3,
        "grade": 3,
        "marks": 3,
        "result": 2,
        "course": 2,
        "teacher": 2,
        "class": 1,
        "attendance": 3,
        "assignment": 2,
        "timetable": 3,
        "lecture": 2,
        "registration": 2,
    },
    "Accounts / Fees": {
        "fee": 3,
        "fees": 3,
        "challan": 3,
        "refund": 3,
        "fine": 2,
        "scholarship": 3,
        "payment": 3,
        "invoice": 3,
        "voucher": 3,
        "charged": 2,
        "dues": 3,
    },
    "Transport": {
        "bus": 3,
        "transport": 3,
        "driver": 3,
        "route": 2,
        "pickup": 3,
        "shuttle": 3,
        "van": 2,
        "late": 1,
    },
    "Cafeteria": {
        "cafeteria": 3,
        "cafe": 3,
        "food": 3,
        "canteen": 3,
        "meal": 2,
        "hygiene": 2,
        "price": 1,
        "lunch": 2,
        "stale": 3,
    },
    "Harassment": {
        "harass": 3,
        "harassment": 3,
        "harassed": 3,
        "bully": 3,
        "bullying": 3,
        "threat": 3,
        "threatened": 3,
        "abuse": 3,
        "inappropriate": 2,
        "stalking": 3,
        "unsafe": 2,
    },
}

HIGH_WORDS = {
    "fire",
    "smoke",
    "smoking",
    "sparking",
    "spark",
    "sparks",
    "shock",
    "injury",
    "injured",
    "gas",
    "flood",
    "flooding",
    "unsafe",
    "emergency",
    "threat",
    "threatened",
    "threatening",
    "exam tomorrow",
    "deadline today",
}
MEDIUM_WORDS = {"not working", "broken", "leak", "leaking", "outage", "down", "urgent"}


@dataclass(frozen=True)
class Suggestion:
    category: str | None
    confidence: float
    priority: str
    priority_reason: str
    model_version: str
    latency_ms: int
    input_hash: str


def _normalise(text: str) -> str:
    return re.sub(r"\s+", " ", text.lower()).strip()


def input_hash(title: str, description: str) -> str:
    return hashlib.sha256(_normalise(f"{title} {description}").encode()).hexdigest()


def _score(text: str) -> dict[str, int]:
    words = set(re.findall(r"[a-z][a-z\-]*", text))
    scores: dict[str, int] = {}
    for category, keywords in CATEGORY_KEYWORDS.items():
        score = 0
        for kw, weight in keywords.items():
            if " " in kw:
                hit = kw in text
            else:
                hit = kw in words or (len(kw) >= 5 and any(w.startswith(kw) for w in words))
            if hit:
                score += weight
        if score:
            scores[category] = score
    return scores


def classify(title: str, description: str) -> tuple[str | None, float]:
    """Return (category name, confidence 0-1). Confidence below MIN_CONFIDENCE means no suggestion."""
    text = _normalise(f"{title} {title} {description}")  # title counts double
    scores = _score(text)
    if not scores:
        return None, 0.0
    ranked = sorted(scores.items(), key=lambda kv: kv[1], reverse=True)
    best, best_score = ranked[0]
    runner_up = ranked[1][1] if len(ranked) > 1 else 0
    strength = min(1.0, best_score / 6)  # 6+ points of evidence = full strength
    margin = (best_score - runner_up) / best_score
    confidence = round(0.5 * strength + 0.5 * margin, 2)
    return best, confidence


def suggest_priority(title: str, description: str) -> tuple[str, str]:
    """Never returns CRITICAL: staff must confirm Critical (Art. 9.7)."""
    text = _normalise(f"{title} {description}")
    for level, words in (("HIGH", HIGH_WORDS), ("MEDIUM", MEDIUM_WORDS)):
        for word in sorted(words):
            if re.search(rf"\b{re.escape(word)}\b", text):
                return level, f"mentions '{word}'"
    return "LOW", "no urgency words found"


def suggest(title: str, description: str) -> Suggestion:
    started = time.perf_counter()
    category, confidence = classify(title, description)
    priority, reason = suggest_priority(title, description)
    latency = int((time.perf_counter() - started) * 1000)
    return Suggestion(
        category=category if confidence >= MIN_CONFIDENCE else None,
        confidence=confidence,
        priority=priority,
        priority_reason=reason,
        model_version=MODEL_VERSION,
        latency_ms=latency,
        input_hash=input_hash(title, description),
    )


def similarity(a: str, b: str) -> float:
    """0-1 text similarity used for the duplicate warning."""
    return round(SequenceMatcher(None, _normalise(a), _normalise(b)).ratio(), 3)
