"""Public catalogue: universities, scholarships, city living costs, live FX and cost estimates."""

from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, Query, Request
from pydantic import BaseModel, ConfigDict, Field

from app import integrations
from app.ai import engine
from app.ai.kb import load_kb
from app.ai.matching import estimate
from app.core import ApiError, client_key, guest_daily_limiter, guest_limiter, not_found

router = APIRouter(prefix="/catalog", tags=["catalog"])

Country = Literal["UK", "Ireland", "UAE"]


def _summary(u: dict) -> dict:
    out = {k: v for k, v in u.items() if k != "courses"}
    out["course_count"] = len(u.get("courses", []))
    for name, field in (("fee_from", "fee"), ("ielts_from", "ielts_min"), ("percent_from", "min_percentage")):
        out[name] = min((c[field] for c in u.get("courses", []) if c.get(field)), default=None)
    return out


@router.get("/universities")
def universities(
    country: Country | None = None,
    q: str | None = Query(None, max_length=80),
    subject: str | None = Query(None, max_length=60),
):
    items = load_kb().universities
    if country:
        items = [u for u in items if u["country"] == country]
    if q:
        ql = q.lower().strip()
        items = [
            u
            for u in items
            if ql in u["name"].lower()
            or ql in u["short_name"].lower()
            or ql in (u.get("city") or "").lower()
            or any(ql in c["name"].lower() for c in u["courses"])
        ]
    if subject:
        sl = subject.lower().strip()
        items = [
            u
            for u in items
            if any(sl in s.lower() for s in u.get("subject_strengths", []))
            or any(sl in c["name"].lower() for c in u["courses"])
        ]
    items = sorted(items, key=lambda u: (u.get("qs_rank") or 9999, u["name"]))
    return {"items": [_summary(u) for u in items]}


@router.get("/universities/{uni_id}")
def university(uni_id: str):
    uni = load_kb().university(uni_id)
    if not uni:
        raise not_found("University")
    scholarships = [s for s in load_kb().scholarships if s.get("university") == uni_id]
    return {**uni, "scholarships": scholarships}


@router.get("/scholarships")
def scholarships(
    country: Country | None = None,
    level: Literal["Masters", "Undergraduate", "PhD"] | None = None,
    funding: Literal["full", "partial"] | None = None,
):
    items = load_kb().scholarships
    if country:
        items = [s for s in items if s["country"] == country]
    if level:
        items = [
            s
            for s in items
            if not s.get("level_of_study") or any(level.lower()[:5] in lv.lower() for lv in s["level_of_study"])
        ]
    if funding:
        items = [s for s in items if s.get("funding_level") == funding]
    return {"items": sorted(items, key=lambda s: (s.get("funding_level") != "full", -(s.get("amount_gbp") or 0)))}


@router.get("/cities")
def cities(country: Country | None = None):
    items = load_kb().cities
    return {"items": [c for c in items if not country or c["country"] == country]}


@router.get("/fx")
def fx():
    return integrations.current_fx()


class EstimateIn(BaseModel):
    university_id: str = Field(max_length=80)
    course_name: str | None = Field(None, max_length=160)
    tier: Literal["min", "realistic", "comfortable"] = "realistic"


@router.post("/estimate")
def cost_estimate(body: EstimateIn):
    uni = load_kb().university(body.university_id)
    if not uni:
        raise not_found("University")
    course = None
    if body.course_name:
        course = next((c for c in uni["courses"] if c["name"] == body.course_name), None)
        if course is None:
            raise ApiError(
                422,
                "unknown_course",
                "That course isn't listed for this university.",
                {"course_name": "Unknown course"},
            )
    elif uni["courses"]:
        course = uni["courses"][0]
    return {
        **estimate(uni, course, body.tier, integrations.fx_rates()),
        "course": course,
        "university": {"id": uni["id"], "name": uni["name"]},
    }


class AskIn(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)
    question: str = Field(min_length=3, max_length=300)


@router.post("/ask")
async def ask(body: AskIn, request: Request):
    """Try Priya without an account. The question and answer are not stored."""
    guest_limiter.check(client_key(request))
    guest_daily_limiter.check("all")
    return await engine.guest_answer(body.question)
