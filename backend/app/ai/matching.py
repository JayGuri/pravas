"""Personalised recommendations: university fit, cost estimates, scholarship matches and next steps.

Everything is computed from the KB and the student's profile with transparent rules; each match
carries the reasons behind it. FX rates (INR per unit) come from the live refresher with the KB's
April-2026 reference rates as fallback.
"""

from __future__ import annotations

import re
from statistics import median

from app.ai.kb import load_kb
from app.ai.scoring import months_until

TIERS = ("min", "realistic", "comfortable")


def _quick(key: str, default: float) -> float:
    val = load_kb().comprehensive.get("quick_reference", {}).get(key)
    try:
        return float(val)
    except (TypeError, ValueError):
        return default


def city_cost(uni: dict) -> dict | None:
    kb = load_kb()
    by_id = {c["id"]: c for c in kb.cities}
    if (c := by_id.get((uni.get("city") or "").lower())) is not None:
        return c
    same = [c for c in kb.cities if c["country"] == uni.get("country") and c["id"] != "london"]
    if not same:
        return None
    # A typical (median) city in that country stands in for towns the cost dataset doesn't cover.
    mid = median(c["monthly"]["realistic"] for c in same)
    return min(same, key=lambda c: abs(c["monthly"]["realistic"] - mid))


def _years(duration: str | None) -> float:
    m = re.search(r"(\d+(?:\.\d+)?)", duration or "")
    return float(m.group(1)) if m else 1.0


def estimate(uni: dict, course: dict | None, tier: str, fx: dict[str, float]) -> dict:
    """First-year cost estimate in the university's currency and in INR."""
    tier = tier if tier in TIERS else "realistic"
    currency = (course or {}).get("currency") or uni.get("currency") or "GBP"
    years = _years((course or {}).get("duration"))
    tuition = float((course or {}).get("fee") or 0)
    city = city_cost(uni)
    months = 12 if years <= 1 else 9
    living = float(city["monthly"][tier]) * months if city else 0.0
    notes = []
    if currency == "GBP":
        ihs = _quick("uk_ihs_1yr_masters_total_gbp", 1164) if years <= 1 else _quick("uk_ihs_per_year_student_gbp", 776)
        visa = _quick("uk_visa_fee_gbp_from_april_8_2026", 558) + ihs
        notes.append("UK student visa fee + Immigration Health Surcharge")
    elif currency == "EUR":
        visa = _quick("ireland_visa_fee_eur", 60) + _quick("ireland_gnib_registration_eur", 300)
        notes.append("Irish study visa + IRP registration; private health insurance extra")
    else:
        visa = 0.0
        notes.append("UAE student visa is usually arranged by the university; fees vary")
    if not tuition:
        notes.append("tuition not listed for this course; check with a counsellor")
    if not city:
        notes.append("living cost unavailable for this city")
    total = tuition + living + visa
    rate = fx.get(currency) or load_kb().fallback_fx.get(currency, 0)
    return {
        "currency": currency,
        "tuition": round(tuition),
        "living": round(living),
        "visa_and_health": round(visa),
        "total": round(total),
        "total_inr": round(total * rate),
        "fx_rate": rate,
        "months_living": months,
        "breakdown_note": f"{tier.capitalize()} lifestyle in {city['city'] if city else uni.get('city')}, "
        f"{months} months. " + "; ".join(notes) + ".",
    }


def _words(text: str | None) -> set[str]:
    return set(re.findall(r"[a-z]+", (text or "").lower())) - {"msc", "ma", "mba", "in", "and", "of", "the", "with"}


def best_course(uni: dict, profile: dict) -> tuple[dict | None, int]:
    """Pick the course closest to the student's interest. Returns (course, relevance 0-3)."""
    want = _words(profile.get("course_interest")) | _words(profile.get("field"))
    level = profile.get("education_level")
    courses = uni.get("courses", [])
    if level == "Undergraduate":
        courses = [c for c in courses if c["level"] == "Undergraduate"]
    elif level == "Postgraduate":
        courses = [c for c in courses if c["level"] != "Undergraduate"]
    if not courses:
        return None, 0
    if (profile.get("course_interest") or "").upper().startswith("MBA"):
        mba = [c for c in courses if c["level"] == "MBA" or "mba" in c["name"].lower()]
        if mba:
            return mba[0], 3
    overlap, course = max(((len(want & _words(c["name"])), c) for c in courses), key=lambda x: x[0])
    return course, min(overlap, 3)


def match_university(uni: dict, profile: dict, fx: dict[str, float]) -> dict:
    course, relevance = best_course(uni, profile)
    reasons: list[str] = []
    fit_score = 0.0

    strengths = " ".join(uni.get("subject_strengths", [])).lower()
    if relevance and course:
        fit_score += 15 + 8 * relevance
        reasons.append(f"Offers {course['name']}")
    if profile.get("field") and any(w in strengths for w in _words(profile["field"])):
        fit_score += 10
        reasons.append(f"Known for {profile['field']}")

    if uni["country"] in (profile.get("target_countries") or []):
        fit_score += 10
        reasons.append(f"In your target country ({uni['country']})")

    gpa = profile.get("gpa_percent")
    ielts = profile.get("test_score") if profile.get("test_type") == "IELTS" else None
    need_pct, need_ielts = (course or {}).get("min_percentage"), (course or {}).get("ielts_min")
    margin = gpa - need_pct if gpa is not None and need_pct else None
    if margin is not None:
        if margin >= 0:
            fit_score += min(20, 10 + margin)
            reasons.append(f"Your {gpa:g}% meets the {need_pct}% requirement")
        else:
            reasons.append(f"Needs {need_pct}% (you have {gpa:g}%)")
    ielts_short = ielts is not None and bool(need_ielts) and ielts < need_ielts
    if ielts is not None and need_ielts:
        if ielts_short:
            reasons.append(f"Needs IELTS {need_ielts:g} (you have {ielts:g})")
        else:
            fit_score += 8
            reasons.append(f"IELTS {ielts:g} meets the {need_ielts:g} minimum")

    est = estimate(uni, course, "realistic", fx)
    budget = profile.get("budget_lakh")
    if budget and est["total_inr"]:
        gap_l = est["total_inr"] / 1e5 - budget
        if gap_l <= 0:
            fit_score += 15
            reasons.append(f"Within your ₹{budget:g} L budget")
        elif gap_l <= 0.2 * budget:
            fit_score += 5
            reasons.append(f"About ₹{gap_l:.0f} L above budget; scholarships or a loan could bridge it")
        else:
            fit_score -= min(35, 10 + gap_l)  # the further out of reach the money is, the lower it ranks
            reasons.append(f"About ₹{gap_l:.0f} L above your budget")

    tier = uni.get("acceptance_tier")
    if (margin is not None and margin < 0) or ielts_short:
        fit = "reach"  # below a stated requirement
    elif tier == "highly_selective":
        fit = "match" if margin is not None and margin >= 10 else "reach"
    elif tier == "selective":
        fit = "safe" if margin is not None and margin >= 15 else "match"
    else:
        fit = "safe"
    base = {k: v for k, v in uni.items() if k != "courses"}
    over = est["total_inr"] / 1e5 - budget if budget and est["total_inr"] else 0
    return {
        **base,
        "fit": fit,
        "fit_score": round(max(fit_score, 0)),
        "reasons": reasons,
        "course": course,
        "estimate": est,
        "over_budget_lakh": round(over, 1) if over > 0.5 else None,
    }


QUOTA = {"reach": 0.25, "match": 0.4, "safe": 0.35}


def recommend_universities(profile: dict, fx: dict[str, float], limit: int = 8) -> list[dict]:
    """A balanced shortlist: roughly a quarter reach, 40% match, a third safe, best fit first within each,
    with every target country represented when it has options."""
    targets = profile.get("target_countries") or []
    pool = [u for u in load_kb().universities if not targets or u["country"] in targets]
    matches = sorted(
        (match_university(u, profile, fx) for u in pool), key=lambda m: (-m["fit_score"], m.get("qs_rank") or 9999)
    )
    picked: list[dict] = []
    for fit, share in QUOTA.items():
        picked += [m for m in matches if m["fit"] == fit][: max(1, round(limit * share))]
    picked = sorted(picked, key=lambda m: -m["fit_score"])[:limit]
    for m in matches:  # top up if a bucket was short
        if len(picked) >= limit:
            break
        if m not in picked:
            picked.append(m)
    min_per = max(1, limit // (2 * len(targets))) if targets else 0
    for country in targets:  # give every target country a fair share of the list
        spare = (m for m in matches if m["country"] == country and m not in picked)
        while sum(m["country"] == country for m in picked) < min_per:
            best = next(spare, None)
            counts = {c: sum(x["country"] == c for x in picked) for c in targets}
            over = max(counts, key=counts.get)
            if best is None or counts[over] <= min_per:
                break
            drop = min((x for x in picked if x["country"] == over), key=lambda x: x["fit_score"])
            picked[picked.index(drop)] = best
    order = {"safe": 0, "match": 1, "reach": 2}  # realistic options first
    return sorted(picked, key=lambda m: (order[m["fit"]], -m["fit_score"]))


def uk_typical_lakh(fx: dict[str, float]) -> tuple[float, float]:
    """Median realistic first-year total in INR lakh: (London, outside London)."""
    totals: dict[bool, list[float]] = {True: [], False: []}
    for u in load_kb().universities:
        if u["country"] == "UK":
            totals[u["city"] == "London"] += [estimate(u, c, "realistic", fx)["total_inr"] / 1e5 for c in u["courses"]]
    return median(totals[True]), median(totals[False])


def recommend_scholarships(profile: dict, shortlist_ids: set[str] | None = None, limit: int = 6) -> list[dict]:
    targets = set(profile.get("target_countries") or [])
    level = "undergrad" if profile.get("education_level") == "Undergraduate" else "master"
    field_words = _words(profile.get("field")) | _words(profile.get("course_interest"))
    out = []
    for s in load_kb().scholarships:
        if (targets and s["country"] not in targets) or s.get("india_eligible") is False:
            continue
        levels = " ".join(s.get("level_of_study") or []).lower()
        if levels and level not in levels and "all" not in levels:
            continue
        score, reasons = 40, [f"Open to Indian students in {s['country']}"]
        subjects = " ".join(s.get("eligible_subjects") or []).lower()
        if not subjects or "all" in subjects:
            score += 10
        elif field_words & _words(subjects):
            score += 25
            reasons.append(f"Targets {profile.get('field') or 'your field'}")
        else:
            score -= 10
        if s.get("funding_level") == "full":
            score += 10
            reasons.append("Fully funded")
        if shortlist_ids and s.get("university") in shortlist_ids:
            score += 15
            reasons.append("Offered by a university on your shortlist")
        if (profile.get("gpa_percent") or 0) >= 60 and s.get("funding_level") == "full":
            score += 5
        # We don't ask for gender or track live cycles: rank restricted or closed awards lower and say why.
        if re.search(r"female applicants only|women only", s.get("eligibility_summary") or "", re.I):
            score -= 20
            reasons.append("For women applicants only")
        if re.search(r"\bclosed\b", s.get("deadline_note") or "", re.I):
            score -= 15
            reasons.append("The last round has closed; watch for the next one")
        out.append({**s, "match_score": max(score, 0), "reasons": reasons})
    out.sort(key=lambda s: -s["match_score"])
    return out[:limit]


def next_steps(profile: dict, has_appointment: bool) -> list[dict]:
    steps: list[dict] = []

    def add(sid: str, title: str, detail: str, priority: str, label: str | None = None, href: str | None = None):
        step = {"id": sid, "title": title, "detail": detail, "priority": priority}
        if label and href:
            step["action"] = {"label": label, "href": href}
        steps.append(step)

    months = months_until(profile.get("intake"))
    if not has_appointment:
        urgent = months is not None and months <= 9
        add(
            "book",
            "Book a free counselling session",
            "A Pravas counsellor will review your shortlist and plan applications with you."
            + (" Your intake is close, so it's worth doing this week." if urgent else ""),
            "high" if urgent else "medium",
            "Pick a slot",
            "/app/sessions",
        )
    stage = profile.get("test_stage")
    if stage in (None, "not_started"):
        add(
            "test",
            "Plan your English test",
            "Most UK and Irish Masters need IELTS 6.5 (or PTE 58+). Results take about 2 weeks; "
            "book at least 3 months before deadlines.",
            "high",
        )
    elif stage == "preparing":
        add(
            "test",
            "Lock in your test date",
            "Booking a date keeps preparation focused. Aim to finish before you apply.",
            "medium",
        )
    if any(not profile.get(f) for f in ("course_interest", "intake", "budget_lakh", "gpa_percent")):
        add(
            "profile",
            "Complete your profile",
            "Your course, intake, budget and grades sharpen your matches and cost estimates.",
            "medium",
            "Edit profile",
            "/app/profile",
        )
    if months is not None and 0 <= months <= 12:
        add(
            "docs",
            "Start your documents",
            "Transcripts, SOP, two LORs, passport and CV. Your SOP takes the longest, so start it now.",
            "high",
        )
    if profile.get("scholarship_interest") or (profile.get("budget_lakh") or 99) < 30:
        add(
            "scholarships",
            "Shortlist scholarships",
            "Many scholarships close months before courses start; check the deadlines on your matches.",
            "medium",
        )
    if not profile.get("budget_lakh"):
        add(
            "budget",
            "Estimate your total cost",
            "Use the cost estimator to see tuition, living and visa costs in rupees.",
            "low",
            "Open estimator",
            "/costs",
        )
    order = {"high": 0, "medium": 1, "low": 2}
    return sorted(steps, key=lambda s: order[s["priority"]])


def first_year_costs_lakh(fx: dict[str, float]) -> dict[str, tuple[float, float]]:
    """(cheapest, median) realistic first-year total in INR lakh per country, from the KB at these FX rates."""
    out: dict[str, tuple[float, float]] = {}
    for country in {u["country"] for u in load_kb().universities}:
        totals = sorted(
            estimate(u, c, "realistic", fx)["total_inr"] / 1e5
            for u in load_kb().universities
            if u["country"] == country
            for c in u["courses"]
        )
        if totals:
            out[country] = (totals[0], median(totals))
    return out
