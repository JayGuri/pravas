"""Signed-in student: profile, recommendations, chat with Priya, and counselling appointments."""

from __future__ import annotations

import re
import secrets
from datetime import UTC, date, datetime, timedelta, timezone
from typing import Literal

from fastapi import APIRouter, Depends, Query
from fastapi.responses import Response
from pydantic import BaseModel, EmailStr, Field, field_validator
from pymongo.errors import DuplicateKeyError

from app import integrations
from app.ai import engine
from app.ai.kb import load_kb
from app.ai.matching import next_steps, recommend_scholarships, recommend_universities
from app.ai.scoring import completeness, months_until, score_lead
from app.config import settings
from app.core import ApiError, chat_limiter, current_user, iso, not_found, now, oid, require_student
from app.db import get_db
from app.serialize import (
    appointment_out,
    conversation_summary,
    profile_out,
    score_out,
    student_conversation_out,
    turn_out,
)

router = APIRouter(tags=["student"])

IST = timezone(timedelta(hours=5, minutes=30), "Asia/Kolkata")  # India has no DST


async def _lead(user: dict) -> dict:
    return await engine.get_or_create_lead_for_user(get_db(), user)


def _profile_payload(lead: dict) -> dict:
    return {"profile": profile_out(lead), "completeness": completeness(lead), "score": score_out(lead)}


# ── Profile ──────────────────────────────────────────────────────────────
class ProfilePatch(BaseModel):
    name: str | None = Field(None, min_length=2, max_length=80)
    email: EmailStr | None = None
    location: str | None = Field(None, max_length=60)
    education_level: Literal["Undergraduate", "Postgraduate"] | None = None
    field: str | None = Field(None, max_length=60)
    institution: str | None = Field(None, max_length=120)
    gpa_percent: float | None = Field(None, ge=35, le=100)
    target_countries: list[Literal["UK", "Ireland", "UAE"]] | None = Field(None, max_length=3)
    course_interest: str | None = Field(None, max_length=100)
    intake: str | None = Field(None, max_length=30)
    test_type: Literal["IELTS", "PTE", "TOEFL"] | None = None
    test_score: float | None = Field(None, ge=0, le=120)
    test_stage: Literal["not_started", "preparing", "completed"] | None = None
    budget_lakh: float | None = Field(None, ge=1, le=500)
    scholarship_interest: bool | None = None
    work_experience_years: float | None = Field(None, ge=0, le=40)

    @field_validator("intake")
    @classmethod
    def _intake(cls, v: str | None) -> str | None:
        if v and months_until(v) is None:
            raise ValueError("Use the form 'September 2027'")
        return v.strip().title() if v else v


@router.get("/me/profile")
async def get_profile(user: dict = Depends(require_student)):
    return _profile_payload(await _lead(user))


@router.patch("/me/profile")
async def patch_profile(body: ProfilePatch, user: dict = Depends(require_student)):
    db = get_db()
    lead = await _lead(user)
    values = body.model_dump(exclude_unset=True)
    cleared = [k for k, v in values.items() if v in (None, "", [])]
    engine.merge_fields(lead, values, "confirmed", "self")
    for k in cleared:  # the student explicitly cleared a field
        lead[k] = [] if k == "target_countries" else None
        lead["field_meta"].pop(k, None)
    lead["score"] = score_lead(lead, lead.get("flags"), 0, await engine.has_booked_appointment(db, lead))
    await db.leads.update_one(
        {"_id": lead["_id"]},
        {"$set": {**{k: lead.get(k) for k in values}, "field_meta": lead["field_meta"], "score": lead["score"]}},
    )
    return _profile_payload(lead)


@router.get("/me/recommendations")
async def recommendations(user: dict = Depends(require_student)):
    db = get_db()
    lead = await _lead(user)
    unis = recommend_universities(lead, integrations.fx_rates())
    targets = lead.get("target_countries") or []
    return {
        "universities": unis,
        "scholarships": recommend_scholarships(lead, {u["id"] for u in unis}),
        "costs": [c for c in load_kb().cities if not targets or c["country"] in targets],
        "next_steps": next_steps(lead, await engine.has_booked_appointment(db, lead)),
        "fx": integrations.current_fx(),
    }


# ── Conversations ───────────────────────────────────────────────────────
@router.get("/me/conversations")
async def my_conversations(user: dict = Depends(require_student)):
    lead = await _lead(user)
    convs = await get_db().conversations.find({"lead_id": lead["_id"]}).sort("started_at", -1).to_list(100)
    return {"items": [conversation_summary(c, lead.get("name")) for c in convs]}


async def _own_conversation(conv_id: str, user: dict) -> dict:
    lead = await _lead(user)
    conv = await get_db().conversations.find_one({"_id": oid(conv_id, "Conversation"), "lead_id": lead["_id"]})
    if not conv:
        raise not_found("Conversation")
    return conv


@router.get("/me/conversations/{conv_id}")
async def my_conversation(conv_id: str, user: dict = Depends(require_student)):
    return student_conversation_out(await _own_conversation(conv_id, user))


class NewConversationIn(BaseModel):
    language: Literal["en-IN", "hi-IN", "mr-IN"] = "en-IN"


@router.post("/chat/conversations", status_code=201)
async def new_conversation(body: NewConversationIn | None = None, user: dict = Depends(require_student)):
    chat_limiter.check(f"chat:{user['_id']}")
    db = get_db()
    lead = await _lead(user)
    # Close earlier open web chats so they get briefs and don't linger as "live".
    async for old in db.conversations.find({"lead_id": lead["_id"], "channel": "web", "status": "active"}):
        await engine.end_conversation(db, old)
    lead = await db.leads.find_one({"_id": lead["_id"]})
    conv = await engine.start_conversation(db, lead, "web", (body or NewConversationIn()).language)
    return student_conversation_out(conv)


class MessageIn(BaseModel):
    text: str = Field(min_length=1, max_length=1000)

    @field_validator("text")
    @classmethod
    def _strip(cls, v: str) -> str:
        if not v.strip():
            raise ValueError("Message can't be empty")
        return v.strip()


@router.post("/chat/conversations/{conv_id}/messages")
async def send_message(conv_id: str, body: MessageIn, user: dict = Depends(require_student)):
    chat_limiter.check(f"chat:{user['_id']}")
    conv = await _own_conversation(conv_id, user)
    if conv["status"] != "active":
        raise ApiError(409, "conversation_ended", "This conversation has ended. Start a new one to keep chatting.")
    if sum(1 for t in conv["turns"] if t["role"] == "user") >= settings.MAX_WEB_TURNS:
        raise ApiError(409, "conversation_limit", "This conversation is very long. Start a new one to continue.")
    result = await engine.handle_turn(get_db(), conv, body.text)
    lead = result["lead"]
    return {
        "turn": turn_out(result["turn"]),
        "user_turn": turn_out(result["user_turn"]),
        "profile": profile_out(lead),
        "score": score_out(lead),
        "completeness": completeness(lead),
        "updated_fields": result["updated_fields"],
    }


@router.post("/chat/conversations/{conv_id}/end")
async def end_chat(conv_id: str, user: dict = Depends(require_student)):
    conv = await _own_conversation(conv_id, user)
    return student_conversation_out(await engine.end_conversation(get_db(), conv))


# ── Appointments ────────────────────────────────────────────────────────
def _slot_times(day: date) -> list[datetime]:
    if day.weekday() == 6:  # closed on Sundays
        return []
    start = datetime(day.year, day.month, day.day, settings.SLOT_START_HOUR, tzinfo=IST)
    count = (settings.SLOT_END_HOUR - settings.SLOT_START_HOUR) * 60 // settings.SLOT_MINUTES
    return [(start + timedelta(minutes=i * settings.SLOT_MINUTES)).astimezone(UTC) for i in range(count)]


async def _counsellors(db) -> list[dict]:
    return await db.users.find({"role": "counsellor", "active": {"$ne": False}}, {"name": 1}).to_list(100)


@router.get("/appointments/slots")
async def slots(date_: date = Query(alias="date"), user: dict = Depends(current_user)):
    db = get_db()
    today_ist = now().astimezone(IST).date()
    if date_ < today_ist or date_ > today_ist + timedelta(days=60):
        raise ApiError(422, "invalid_date", "Choose a date within the next 60 days.", {"date": "Out of range"})
    times = _slot_times(date_)
    staff = len(await _counsellors(db))
    booked: dict[datetime, int] = {}
    mine: set[datetime] = set()
    if times:
        async for a in db.appointments.find({"status": "booked", "starts_at": {"$gte": times[0], "$lte": times[-1]}}):
            booked[a["starts_at"]] = booked.get(a["starts_at"], 0) + 1
            if a["student_id"] == user["_id"]:
                mine.add(a["starts_at"])
    cutoff = now() + timedelta(hours=1)
    return {
        "date": date_.isoformat(),
        "timezone": "Asia/Kolkata",
        "counsellors": staff,
        "slots": [
            {"starts_at": iso(t), "available": t > cutoff and booked.get(t, 0) < staff and t not in mine} for t in times
        ],
    }


class BookIn(BaseModel):
    starts_at: datetime
    mode: Literal["video", "phone"] = "video"
    topic: str = Field("", max_length=300)


@router.post("/appointments", status_code=201)
async def book(body: BookIn, user: dict = Depends(require_student)):
    db = get_db()
    starts = body.starts_at if body.starts_at.tzinfo else body.starts_at.replace(tzinfo=UTC)
    starts = starts.astimezone(UTC).replace(microsecond=0)
    if starts not in _slot_times(starts.astimezone(IST).date()):
        raise ApiError(422, "invalid_slot", "Pick one of the listed time slots.", {"starts_at": "Not a valid slot"})
    if starts <= now() + timedelta(hours=1):
        raise ApiError(422, "invalid_slot", "Slots must be at least an hour from now.")
    if body.mode == "phone" and not (user.get("phone") and user.get("phone_verified")):
        raise ApiError(422, "phone_required", "Add and verify your phone number for a phone session, or choose video.")
    upcoming = await db.appointments.count_documents(
        {"student_id": user["_id"], "status": "booked", "starts_at": {"$gte": now()}}
    )
    if upcoming >= 3:
        raise ApiError(409, "too_many_bookings", "You already have 3 upcoming sessions. Cancel one to book another.")
    if await db.appointments.find_one({"student_id": user["_id"], "status": "booked", "starts_at": starts}):
        raise ApiError(409, "slot_taken", "You already have a session at that time.")

    lead = await _lead(user)
    counsellors = await _counsellors(db)
    preferred = (lead.get("assigned_to") or {}).get("id")
    counsellors.sort(key=lambda c: c["_id"] != preferred)  # the assigned counsellor first
    for c in counsellors:
        appt = {
            "starts_at": starts,
            "duration_min": settings.SLOT_MINUTES,
            "mode": body.mode,
            "topic": body.topic.strip(),
            "status": "booked",
            "counsellor_id": c["_id"],
            "counsellor": {"id": c["_id"], "name": c["name"]},
            "student_id": user["_id"],
            "student": {"id": user["_id"], "name": user["name"]},
            "lead_id": lead["_id"],
            "meeting_link": f"https://meet.jit.si/PravasCounselling-{secrets.token_urlsafe(9)}"
            if body.mode == "video"
            else None,
            "created_at": now(),
        }
        try:
            appt["_id"] = (await db.appointments.insert_one(appt)).inserted_id
        except DuplicateKeyError:
            continue  # that counsellor was just booked; try the next one
        lead["score"] = score_lead(lead, lead.get("flags"), 0, True)
        await db.leads.update_one({"_id": lead["_id"]}, {"$set": {"score": lead["score"], "last_contact_at": now()}})
        return appointment_out(appt)
    raise ApiError(409, "slot_taken", "That slot was just taken. Please pick another time.")


def _visible(user: dict) -> dict:
    if user["role"] == "admin":
        return {}
    if user["role"] == "counsellor":
        return {"counsellor_id": user["_id"]}
    return {"student_id": user["_id"]}


@router.get("/appointments")
async def list_appointments(scope: Literal["upcoming", "past", "all"] = "upcoming", user: dict = Depends(current_user)):
    query = _visible(user)
    if scope == "upcoming":
        query["starts_at"] = {"$gte": now() - timedelta(minutes=settings.SLOT_MINUTES)}
    elif scope == "past":
        query["starts_at"] = {"$lt": now()}
    items = await get_db().appointments.find(query).sort("starts_at", 1 if scope == "upcoming" else -1).to_list(200)
    return {"items": [appointment_out(a) for a in items]}


async def _visible_appointment(appt_id: str, user: dict) -> dict:
    appt = await get_db().appointments.find_one({"_id": oid(appt_id, "Appointment"), **_visible(user)})
    if not appt:
        raise not_found("Appointment")
    return appt


@router.post("/appointments/{appt_id}/cancel")
async def cancel(appt_id: str, user: dict = Depends(current_user)):
    db = get_db()
    appt = await _visible_appointment(appt_id, user)
    if appt["status"] != "booked":
        raise ApiError(409, "not_cancellable", "Only booked sessions can be cancelled.")
    await db.appointments.update_one({"_id": appt["_id"]}, {"$set": {"status": "cancelled", "cancelled_at": now()}})
    appt["status"] = "cancelled"
    lead = await db.leads.find_one({"_id": appt.get("lead_id")})
    if lead:
        lead["score"] = score_lead(lead, lead.get("flags"), 0, await engine.has_booked_appointment(db, lead))
        await db.leads.update_one({"_id": lead["_id"]}, {"$set": {"score": lead["score"]}})
    return appointment_out(appt)


def _ics_escape(text: str) -> str:
    text = text.replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,").replace("\n", "\\n")
    return re.sub(r"[\x00-\x1f\x7f]", " ", text)  # no raw CR/LF: they would inject iCalendar properties


@router.get("/appointments/{appt_id}/ics")
async def ics(appt_id: str, user: dict = Depends(current_user)):
    appt = await _visible_appointment(appt_id, user)
    fmt = "%Y%m%dT%H%M%SZ"
    start = appt["starts_at"].astimezone(UTC)
    end = start + timedelta(minutes=appt.get("duration_min", 30))
    where = appt.get("meeting_link") or "Phone call from your Pravas counsellor"
    desc = f"Counselling session with {appt['counsellor']['name']}. Topic: {appt.get('topic') or 'General'}"
    body = "\r\n".join(
        [
            "BEGIN:VCALENDAR",
            "VERSION:2.0",
            "PRODID:-//Pravas//Counselling//EN",
            "METHOD:PUBLISH",
            "BEGIN:VEVENT",
            f"UID:{appt['_id']}@pravas",
            f"DTSTAMP:{now().strftime(fmt)}",
            f"DTSTART:{start.strftime(fmt)}",
            f"DTEND:{end.strftime(fmt)}",
            f"SUMMARY:{_ics_escape('Pravas counselling session')}",
            f"DESCRIPTION:{_ics_escape(desc)}",
            f"LOCATION:{_ics_escape(where)}",
            f"STATUS:{'CANCELLED' if appt['status'] == 'cancelled' else 'CONFIRMED'}",
            "END:VEVENT",
            "END:VCALENDAR",
            "",
        ]
    )
    return Response(
        body,
        media_type="text/calendar",
        headers={"Content-Disposition": f'attachment; filename="pravas-session-{appt["_id"]}.ics"'},
    )
