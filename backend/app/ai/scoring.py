"""Explainable lead scoring: Intent (40) + Financial (30) + Timeline (30) = 100.

Hot ≥ 70, Warm 40–69, Cold < 40 (the original problem statement's tiers). Every point awarded carries a
human-readable reason so counsellors can see *why* a lead is hot, and the rubric is unit-tested.
"""

from __future__ import annotations

import re
from datetime import date
from typing import Any

PROFILE_FIELDS: dict[str, str] = {
    "name": "Name",
    "email": "Email",
    "phone": "Phone",
    "location": "City",
    "education_level": "Level of study",
    "field": "Field of interest",
    "institution": "Current/previous institution",
    "gpa_percent": "Academic score",
    "target_countries": "Target countries",
    "course_interest": "Course",
    "intake": "Intake",
    "test_stage": "English test",
    "budget_lakh": "Budget",
    "work_experience_years": "Work experience",
}
# Stored alongside but not counted toward completeness on their own.
EXTRA_FIELDS = ("test_type", "test_score", "scholarship_interest")
ALL_FIELDS = (*PROFILE_FIELDS, *EXTRA_FIELDS)

_MONTHS = [
    "january",
    "february",
    "march",
    "april",
    "may",
    "june",
    "july",
    "august",
    "september",
    "october",
    "november",
    "december",
]


def empty_profile() -> dict[str, Any]:
    p: dict[str, Any] = dict.fromkeys(ALL_FIELDS)
    p["target_countries"] = []
    p["field_meta"] = {}
    return p


def _filled(v: Any) -> bool:
    return v not in (None, "", [])


def completeness(profile: dict) -> dict:
    missing = [{"field": f, "label": label} for f, label in PROFILE_FIELDS.items() if not _filled(profile.get(f))]
    pct = round(100 * (len(PROFILE_FIELDS) - len(missing)) / len(PROFILE_FIELDS))
    return {"percent": pct, "missing": missing}


def months_until(intake: str | None, today: date | None = None) -> int | None:
    """'September 2027' → whole months from today (negative if past). None if unparseable."""
    if not intake:
        return None
    m = re.match(r"\s*([A-Za-z]+)\s+(\d{4})", intake)
    if not m or m.group(1).lower() not in _MONTHS:
        return None
    today = today or date.today()
    return (int(m.group(2)) - today.year) * 12 + (_MONTHS.index(m.group(1).lower()) + 1 - today.month)


def classify(total: int) -> str:
    return "Hot" if total >= 70 else "Warm" if total >= 40 else "Cold"


def budget_fit(budget: float, targets: list[str]) -> tuple[int, str]:
    """Compare the budget with what a first year really costs in the student's target countries."""
    from app import integrations  # lazy: scoring stays importable without the app's I/O layer
    from app.ai.matching import first_year_costs_lakh

    costs = first_year_costs_lakh(integrations.fx_rates())
    options = [(c, *costs[c]) for c in targets if c in costs] or [(c, *v) for c, v in costs.items()]
    country, cheapest, typical = min(options, key=lambda o: o[2])  # the most affordable target sets the bar
    if budget >= typical:
        return 12, f"budget covers a typical first year in {country} (about ₹{typical:.0f} L)"
    if budget >= cheapest:
        return 7, f"budget covers the more affordable {country} options (typical about ₹{typical:.0f} L)"
    return 2, f"budget is below the cheapest {country} options (from about ₹{cheapest:.0f} L)"


def score_lead(
    profile: dict,
    flags: dict | None = None,
    engagement_turns: int = 0,
    has_appointment: bool = False,
    today: date | None = None,
) -> dict:
    flags = flags or {}
    # Rescoring outside a chat (profile edit, booking) keeps the engagement recorded on the lead.
    engagement_turns = max(engagement_turns, int(profile.get("engagement_turns") or 0))
    reasons: list[str] = []

    def add(bucket: list[int], pts: int, why: str) -> None:
        bucket.append(pts)
        reasons.append(f"+{pts} {why}")

    intent: list[int] = []
    if _filled(profile.get("course_interest")):
        add(intent, 8, f"specific course ({profile['course_interest']})")
    if _filled(profile.get("target_countries")):
        add(intent, 6, f"target country chosen ({', '.join(profile['target_countries'])})")
    if _filled(profile.get("education_level")):
        add(intent, 3, "level of study known")
    if _filled(profile.get("field")):
        add(intent, 3, "field of interest known")
    if _filled(profile.get("institution")):
        add(intent, 3, "academic background shared")
    stage = profile.get("test_stage")
    if stage == "completed":
        add(intent, 8, "English test completed")
    elif stage == "preparing":
        add(intent, 4, "preparing for English test")
    if flags.get("callback_requested") or has_appointment:
        add(intent, 6, "asked to speak with a counsellor")
    if flags.get("competitor_mentioned"):
        add(intent, 3, "actively comparing consultancies")
    if engagement_turns >= 6:
        add(intent, 3, f"engaged conversation ({engagement_turns} messages)")

    financial: list[int] = []
    budget = profile.get("budget_lakh")
    if _filled(budget):
        add(financial, 8, f"budget shared (₹{budget:g} L)")
        pts, why = budget_fit(budget, profile.get("target_countries") or [])
        add(financial, pts, why)
    if profile.get("scholarship_interest"):
        add(financial, 3, "exploring scholarships")
    if flags.get("loan_interest"):
        add(financial, 4, "considering an education loan")
    gpa = profile.get("gpa_percent")
    if _filled(gpa) and gpa >= 60:
        add(financial, 3, f"strong academics ({gpa:g}%) widen scholarship options")

    timeline: list[int] = []
    months = months_until(profile.get("intake"), today)
    if months is not None:
        add(timeline, 8, f"intake chosen ({profile['intake']})")
        if 0 <= months <= 6:
            add(timeline, 16, "intake within 6 months")
        elif 0 <= months <= 12:
            add(timeline, 12, "intake within a year")
        elif 0 <= months <= 18:
            add(timeline, 6, "intake within 18 months")
        else:
            add(timeline, 2, "long-term plan")
    if stage == "completed":
        add(timeline, 4, "test done, ready to apply")
    if has_appointment:
        add(timeline, 2, "counselling session booked")

    i, f, t = min(sum(intent), 40), min(sum(financial), 30), min(sum(timeline), 30)
    total = i + f + t
    return {
        "total": total,
        "intent": i,
        "financial": f,
        "timeline": t,
        "classification": classify(total),
        "reasons": reasons,
    }
