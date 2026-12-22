"""Knowledge base: loads the curated JSON files and turns them into retrievable chunks.

Sources (backend/data/kb):
  universities.json            structured universities + courses (UK, Ireland, UAE)
  scholarships.json            structured scholarships
  cost_of_living.json          city living costs
  counselling_kb.json   counselling knowledge: visas, costs, FAQs, loans, documents, SOP, ...
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path
from typing import Any

from app.config import settings

COUNTRY_NAMES = {"uk": "UK", "ireland": "Ireland", "uae": "UAE"}
CURRENCY_BY_COUNTRY = {"UK": "GBP", "Ireland": "EUR", "UAE": "AED"}
SYMBOL = {"GBP": "£", "EUR": "€", "AED": "AED ", "INR": "₹"}

# Comprehensive-KB sections that are not counselling knowledge (metadata, routing config, style scripts).
_SKIP_SECTIONS = {"_meta", "_integration", "_agent_routing", "_live_metrics", "voice_agent_scripts"}
_MAX_CHUNK_CHARS = 1400


@dataclass
class Chunk:
    id: str
    title: str
    text: str
    source_type: str  # university | course | scholarship | cost | faq | guide | custom
    country: str | None = None
    tags: list[str] = field(default_factory=list)


@dataclass
class KnowledgeBase:
    universities: list[dict]
    scholarships: list[dict]
    cities: list[dict]
    comprehensive: dict
    chunks: list[Chunk]

    def university(self, uni_id: str) -> dict | None:
        return next((u for u in self.universities if u["id"] == uni_id), None)

    @property
    def fallback_fx(self) -> dict[str, float]:
        qr = self.comprehensive.get("quick_reference", {})
        return {
            "GBP": float(qr.get("gbp_inr_approx_april_2026", 112.0)),
            "EUR": float(qr.get("eur_inr_approx_april_2026", 96.0)),
            "AED": 23.0,
        }


# ── helpers ─────────────────────────────────────────────────────────────
def humanize(key: str) -> str:
    key = key.strip("_").replace("_", " ")
    key = re.sub(r"\b(gbp|eur|inr|aed)\b", lambda m: m.group(1).upper(), key)
    key = re.sub(r"\b(uk|ielts|pte|toefl|ihs|sop|lor|cas|gst|psw|mba|msc|ucas|qs)\b", lambda m: m.group(1).upper(), key)
    return key[:1].upper() + key[1:]


def flatten(value: Any, depth: int = 0) -> str:
    """Render nested JSON as compact readable lines (what both BM25 and the LLM see)."""
    pad = "  " * depth
    if isinstance(value, dict):
        lines = []
        for k, v in value.items():
            if isinstance(v, dict | list) and v:
                lines.append(f"{pad}{humanize(k)}:")
                lines.append(flatten(v, depth + 1))
            elif v not in (None, "", [], {}):
                lines.append(f"{pad}{humanize(k)}: {v}")
        return "\n".join(lines)
    if isinstance(value, list):
        if all(not isinstance(v, dict | list) for v in value):
            return f"{pad}" + "; ".join(str(v) for v in value)
        return "\n".join(flatten(v, depth) for v in value)
    return f"{pad}{value}"


def money(amount: float | int | None, currency: str) -> str:
    if amount is None:
        return "n/a"
    return f"{SYMBOL.get(currency, currency + ' ')}{amount:,.0f}"


def _slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")[:60]


# ── normalisation of the structured files ───────────────────────────────
def _normalize_university(raw: dict) -> dict:
    country = raw.get("country", "UK")
    currency = CURRENCY_BY_COUNTRY.get(country, "GBP")
    courses = []
    for c in raw.get("courses", []):
        fee = c.get("fee_gbp") or c.get("fee_eur") or c.get("fee_aed") or c.get("fee")
        courses.append(
            {
                "name": c.get("name"),
                "level": c.get("level", "Masters"),
                "fee": fee,
                "currency": currency,
                "duration": c.get("duration"),
                "ielts_min": c.get("ielts_min"),
                "min_percentage": c.get("min_percentage"),
                "intake": c.get("intake"),
            }
        )
    return {
        "id": raw["id"],
        "name": raw.get("full_name") or raw.get("name"),
        "short_name": raw.get("short_name") or raw.get("full_name"),
        "country": country,
        "city": raw.get("city"),
        "region": raw.get("region"),
        "type": raw.get("type"),
        "qs_rank": raw.get("qs_rank_2026"),
        "website": raw.get("website"),
        "acceptance_tier": raw.get("acceptance_tier"),
        "acceptance_rate": raw.get("acceptance_rate_approx"),
        "tuition_band": raw.get("tuition_band"),
        "subject_strengths": raw.get("subject_strengths", []),
        "notable": raw.get("notable"),
        "intakes": raw.get("intakes", []),
        "deposit_gbp": raw.get("deposit_gbp"),
        "three_year_degree_accepted": raw.get("three_year_indian_degree_accepted"),
        "currency": currency,
        "courses": courses,
    }


def _scholarship_eligibility(s: dict) -> str:
    elig = s.get("eligibility")
    if isinstance(elig, dict):
        return "; ".join(f"{humanize(k)}: {v}" for k, v in elig.items() if isinstance(v, str | int | float))[:400]
    if isinstance(elig, list):
        return "; ".join(map(str, elig))[:400]
    return str(elig or "")[:400]


def _normalize_scholarship(s: dict) -> dict:
    india = s.get("india_specific") or {}
    cycle = s.get("application_cycle_2026_27") or s.get("application_cycle_2027_28") or {}
    deadline = ""
    if isinstance(cycle, dict):
        deadline = "; ".join(f"{humanize(k)}: {v}" for k, v in cycle.items() if isinstance(v, str))
    elif isinstance(cycle, str):
        deadline = cycle
    levels = s.get("level_of_study") or []
    return {
        "id": s["id"],
        "name": s.get("name"),
        "country": s.get("country"),
        "provider": s.get("funded_by") or s.get("administering_body"),
        "type": s.get("type"),
        "funding_level": "full" if s.get("funding_level") == "full" else "partial",
        "amount_summary": s.get("amount_summary") or s.get("amount_note"),
        "amount_gbp": s.get("amount_gbp_approx"),
        "covers": s.get("covers") or [],
        "level_of_study": levels if isinstance(levels, list) else [levels],
        "eligible_subjects": s.get("eligible_subjects") or [],
        "eligibility_summary": _scholarship_eligibility(s),
        "india_eligible": bool(india.get("india_eligible", "India" in str(s.get("eligible_nationalities", "")))),
        "competition": s.get("competition_level"),
        "deadline_note": deadline[:300],
        "url": s.get("official_url"),
        "university": s.get("university"),
        "description": s.get("description"),
    }


def _normalize_cities(cost: dict) -> list[dict]:
    cities = []
    for country_key, entries in cost.items():
        if country_key == "metadata" or not isinstance(entries, dict):
            continue
        for city_key, c in entries.items():
            if not isinstance(c, dict) or "monthly" not in c:
                continue
            cities.append(
                {
                    "id": city_key,
                    "city": humanize(city_key),
                    "country": COUNTRY_NAMES.get(country_key, country_key.upper()),
                    "currency": c.get("currency", "GBP"),
                    "monthly": c["monthly"],
                    "breakdown": c.get("breakdown", {}),
                }
            )
    return cities


# ── chunk builders ──────────────────────────────────────────────────────
def _university_chunks(u: dict) -> list[Chunk]:
    cur = u["currency"]
    head = (
        f"{u['name']} ({u['short_name']}) is a {u.get('type') or 'university'} in {u.get('city')}, {u['country']}. "
        f"QS rank 2026: {u.get('qs_rank') or 'unranked'}. "
        f"Acceptance: {u.get('acceptance_rate') or u.get('acceptance_tier')}. "
        f"Intakes: {', '.join(u.get('intakes') or []) or 'n/a'}. "
        f"Deposit after offer: {money(u.get('deposit_gbp'), 'GBP')}. "
        f"Accepts 3-year Indian degrees: {'yes' if u.get('three_year_degree_accepted') else 'check with university'}. "
        f"Strong subjects: {', '.join(u.get('subject_strengths') or [])}. {u.get('notable') or ''}"
    )
    chunks = [Chunk(f"uni:{u['id']}", u["name"], head, "university", u["country"], ["university", u["id"]])]
    for c in u["courses"]:
        facts = [f"tuition {money(c['fee'], cur)} per year" if c.get("fee") else "tuition not listed"]
        if c.get("duration"):
            facts.append(f"duration {c['duration']}")
        if c.get("ielts_min"):
            facts.append(f"IELTS minimum {c['ielts_min']}")
        if c.get("min_percentage"):
            facts.append(f"minimum {c['min_percentage']}% in an Indian degree")
        if c.get("intake"):
            facts.append(f"intake {c['intake']}")
        text = f"{u['name']}, {c['name']} ({c['level']}): {', '.join(facts)}. City: {u.get('city')}, {u['country']}."
        chunks.append(
            Chunk(
                f"course:{u['id']}:{_slug(c['name'])}",
                f"{u['short_name']} {c['name']}",
                text,
                "course",
                u["country"],
                ["course", u["id"]],
            )
        )
    return chunks


def _scholarship_chunk(s: dict) -> Chunk:
    text = (
        f"{s['name']} ({s['country']}, {s['funding_level']} funding). Provider: {s.get('provider')}. "
        f"Amount: {s.get('amount_summary')}. Covers: {', '.join(s.get('covers') or [])}. "
        f"Level: {', '.join(s.get('level_of_study') or [])}. "
        f"Subjects: {', '.join(map(str, s.get('eligible_subjects') or []))}. "
        f"Eligibility: {s.get('eligibility_summary')}. "
        f"Indian students eligible: {'yes' if s['india_eligible'] else 'no'}. "
        f"Deadlines: {s.get('deadline_note') or 'see official site'}. {s.get('description') or ''}"
    )
    return Chunk(f"scholarship:{s['id']}", s["name"], text, "scholarship", s.get("country"), ["scholarship"])


def _city_chunk(c: dict) -> Chunk:
    cur = c["currency"]
    m = c["monthly"]
    breakdown = ", ".join(f"{humanize(k)} {SYMBOL.get(cur, '')}{v}" for k, v in c["breakdown"].items())
    text = (
        f"Monthly student living expenses in {c['city']}, {c['country']}: basic {money(m.get('min'), cur)}, "
        f"realistic {money(m.get('realistic'), cur)}, comfortable {money(m.get('comfortable'), cur)}. "
        f"Breakdown: {breakdown}."
    )
    return Chunk(f"cost:{c['id']}", f"Cost of living in {c['city']}", text, "cost", c["country"], ["cost", "living"])


def _split(chunk_id: str, title: str, value: Any, source_type: str, country: str | None) -> list[Chunk]:
    """One chunk per section; oversized sections are split into groups of sibling keys (never single
    orphan values), and every chunk text starts with its title so it is self-explanatory."""

    def make(cid: str, ttl: str, body: str) -> Chunk:
        return Chunk(cid, ttl, f"{ttl}\n{body}"[: _MAX_CHUNK_CHARS * 2], source_type, country, [source_type])

    text = flatten(value)
    if len(text) <= _MAX_CHUNK_CHARS or not isinstance(value, dict):
        return [make(chunk_id, title, text)]

    out: list[Chunk] = []
    group: dict[str, Any] = {}
    size = 0

    def flush() -> None:
        nonlocal group, size
        if group:
            first = next(iter(group))
            names = ", ".join(humanize(k) for k in group if not k.startswith("_")) or humanize(first)
            if len(names) > 70:
                names = names[:67].rsplit(",", 1)[0] + "…"
            out.append(make(f"{chunk_id}.{first}", f"{title} › {names}", flatten(group)))
        group, size = {}, 0

    for k, v in value.items():
        piece = len(flatten({k: v}))
        if piece > _MAX_CHUNK_CHARS and isinstance(v, dict):
            flush()
            out.extend(_split(f"{chunk_id}.{k}", f"{title} › {humanize(k)}", v, source_type, country))
            continue
        if size + piece > _MAX_CHUNK_CHARS:
            flush()
        group[k] = v
        size += piece
    flush()
    return out


def _faq_country(question: str) -> str | None:
    """Tag an FAQ with a country only when its question is about exactly one (e.g. 'work in the UK')."""
    q = question.lower()
    found = {
        c
        for c, pat in (
            ("UK", r"\b(uk|london|britain|england)\b"),
            ("Ireland", r"\b(ireland|irish|dublin)\b"),
            ("UAE", r"\b(uae|dubai)\b"),
        )
        if re.search(pat, q)
    }
    return found.pop() if len(found) == 1 else None


def _comprehensive_chunks(kb: dict, known_names: set[str]) -> list[Chunk]:
    chunks: list[Chunk] = []
    for faq_key, faq in (kb.get("common_faqs") or {}).items():
        if isinstance(faq, dict) and faq.get("question"):
            chunks.append(
                Chunk(
                    f"faq:{faq_key}",
                    faq["question"],
                    f"Q: {faq['question']}\nA: {faq.get('answer', '')}",
                    "faq",
                    _faq_country(faq["question"]),
                    ["faq"],
                )
            )

    for section, body in kb.items():
        if section in _SKIP_SECTIONS or section == "common_faqs" or not isinstance(body, dict):
            continue
        country = COUNTRY_NAMES.get(section)
        rest: dict[str, Any] = {}
        for key, value in body.items():
            if key == "universities" and isinstance(value, dict):
                # Universities not already covered by the structured universities.json
                for uni_key, uni in value.items():
                    if not isinstance(uni, dict):
                        continue
                    name = uni.get("full_name", humanize(uni_key))
                    if name.lower() in known_names:
                        continue
                    clean = {k: v for k, v in uni.items() if k not in {"slug", "full_name"}}
                    chunks.extend(_split(f"kbuni:{uni_key}", name, clean, "university", country))
            elif key not in {"_description", "_note"} and not key.startswith("_voice_agent"):
                rest[key] = value
        if rest:
            chunks.extend(_split(f"guide:{section}", humanize(section), rest, "guide", country))
    return chunks


# What a student sees on a source chip, instead of the knowledge base's own section keys.
_SOURCE_LABELS = {
    "uk": "UK guide",
    "ireland": "Ireland guide",
    "scholarships": "Scholarship guide",
    "all_expenses_complete": "Full cost breakdown",
    "financial_calculator": "First-year cost guide",
    "cost_comparison_table": "Tuition comparison",
    "visa_financial_requirements_calculator": "Visa funds rules",
    "quick_reference": "Key figures",
    "course_comparison_by_field": "Courses by field",
    "university_finder_by_profile": "Universities by profile",
    "sop_guidance": "Statement of purpose guide",
    "ielts_pte_preparation": "IELTS and PTE guide",
    "genuine_student_assessment": "Visa interview guide",
    "consultant_identity": "About Pravas",
}


def public_sources(chunks: list[Chunk], limit: int = 3) -> list[dict]:
    """The passages behind an answer as readable, de-duplicated sources."""
    out: dict[str, dict] = {}
    for c in chunks:
        kind, _, key = c.id.partition(":")
        title = c.title
        if kind in ("guide", "kbuni"):
            title = c.title.split(" › ")[0]
        if kind == "guide":
            title = _SOURCE_LABELS.get(key.split(".")[0], title)
        out.setdefault(title, {"id": c.id, "title": title})
    return list(out.values())[:limit]


def custom_chunk(entry: dict) -> Chunk:
    return Chunk(
        f"custom:{entry['_id']}",
        entry["title"],
        f"{entry['title']}\n{entry['text']}",
        "custom",
        None,
        ["custom", *entry.get("tags", [])],
    )


def _read(path: Path) -> Any:
    with path.open(encoding="utf-8") as f:
        return json.load(f)


@lru_cache
def load_kb(kb_dir: str | None = None) -> KnowledgeBase:
    base = Path(kb_dir or settings.KB_DIR)
    unis_raw = _read(base / "universities.json")
    unis = [_normalize_university(u) for u in (unis_raw["universities"] if isinstance(unis_raw, dict) else unis_raw)]
    sch_raw = _read(base / "scholarships.json")
    schs = [_normalize_scholarship(s) for s in (sch_raw["scholarships"] if isinstance(sch_raw, dict) else sch_raw)]
    cities = _normalize_cities(_read(base / "cost_of_living.json"))
    comp = _read(base / "counselling_kb.json")

    chunks: list[Chunk] = []
    for u in unis:
        chunks.extend(_university_chunks(u))
    chunks.extend(_scholarship_chunk(s) for s in schs)
    chunks.extend(_city_chunk(c) for c in cities)
    chunks.extend(_comprehensive_chunks(comp, {u["name"].lower() for u in unis}))

    # ids must be unique for citations
    seen: dict[str, int] = {}
    for c in chunks:
        if c.id in seen:
            seen[c.id] += 1
            c.id = f"{c.id}~{seen[c.id]}"
        else:
            seen[c.id] = 0
    return KnowledgeBase(unis, schs, cities, comp, chunks)
