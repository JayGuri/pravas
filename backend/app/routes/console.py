"""Counsellor console (roles counsellor and admin): leads, conversations, live feed, knowledge base,
analytics, outbound messages and team management."""

from __future__ import annotations

import asyncio
import math
import secrets
from datetime import UTC, datetime, timedelta, timezone
from typing import Literal

from fastapi import APIRouter, Depends, Query, WebSocket, WebSocketDisconnect
from fastapi.responses import Response
from loguru import logger
from pydantic import BaseModel, EmailStr, Field
from pymongo.errors import DuplicateKeyError

from app import integrations, live
from app.ai import engine, retrieval
from app.ai.nlu import classify_intent
from app.ai.scoring import score_lead
from app.config import settings
from app.core import (
    COOKIE_NAME,
    DEMO_ACCOUNTS,
    ApiError,
    create_purpose_token,
    demo_read_only,
    escape_regex,
    hash_password,
    is_demo_account,
    iso,
    not_found,
    now,
    oid,
    public_user,
    require_admin,
    require_staff,
    require_staff_writer,
    user_from_ticket,
    user_from_token,
)
from app.db import get_db
from app.routes.student import ProfilePatch
from app.serialize import (
    appointment_out,
    conversation_out,
    conversation_summary,
    entry_out,
    gap_out,
    lead_out,
    lead_summary,
    message_out,
)

router = APIRouter(prefix="/console", tags=["console"])

LeadStatus = Literal["new", "contacted", "qualified", "applying", "enrolled", "lost"]


def _page(total: int, page: int, limit: int) -> dict:
    return {"total": total, "page": page, "pages": max(1, math.ceil(total / limit))}


IST = timezone(timedelta(hours=5, minutes=30))  # counsellors work in India, so "today" is an IST day


def ist_midnight(days_ago: int = 0) -> datetime:
    """Start of an IST calendar day, as a UTC datetime for querying."""
    local = now().astimezone(IST).replace(hour=0, minute=0, second=0, microsecond=0) - timedelta(days=days_ago)
    return local.astimezone(UTC)


# ── Overview ─────────────────────────────────────────────────────────────
@router.get("/overview")
async def overview(user: dict = Depends(require_staff)):
    db = get_db()
    week_ago, day_start = now() - timedelta(days=7), ist_midnight()
    counts = {c: await db.leads.count_documents({"score.classification": c}) for c in ("Hot", "Warm", "Cold")}
    convs_today = await db.conversations.count_documents({"started_at": {"$gte": day_start}})
    active = await db.conversations.count_documents({"status": "active"})
    avg = await (
        await db.conversations.aggregate(
            [
                {"$match": {"started_at": {"$gte": week_ago}}},
                {"$project": {"n": {"$size": "$turns"}}},
                {"$group": {"_id": None, "avg": {"$avg": "$n"}}},
            ]
        )
    ).to_list(1)
    appt_q = {"status": "booked", "starts_at": {"$gte": now()}}
    if user["role"] == "counsellor":
        appt_q["counsellor_id"] = user["_id"]
    hot = await db.leads.find({"score.classification": "Hot"}).sort("last_contact_at", -1).to_list(6)
    mine = await db.leads.count_documents({"assigned_to.id": user["_id"], "status": {"$nin": ["enrolled", "lost"]}})
    return {
        "leads": {
            "total": sum(counts.values()),
            "hot": counts["Hot"],
            "warm": counts["Warm"],
            "cold": counts["Cold"],
            "new_this_week": await db.leads.count_documents({"created_at": {"$gte": week_ago}}),
            "assigned_to_me": mine,
        },
        "conversations": {"today": convs_today, "active": active, "avg_turns": round(avg[0]["avg"], 1) if avg else 0},
        "appointments": {"upcoming": await db.appointments.count_documents(appt_q)},
        "kb_gaps": {"open": await db.kb_gaps.count_documents({"status": "open"})},
        "recent_hot": [lead_summary(lead) for lead in hot],
    }


# ── Leads ────────────────────────────────────────────────────────────────
@router.get("/leads")
async def leads(
    q: str | None = Query(None, max_length=80),
    classification: Literal["Hot", "Warm", "Cold"] | None = None,
    status: LeadStatus | None = None,
    assigned: Literal["me", "any", "unassigned"] = "any",
    sort: Literal["score", "recent"] = "score",
    page: int = Query(1, ge=1),
    limit: int = Query(20, ge=1, le=100),
    user: dict = Depends(require_staff),
):
    query: dict = {}
    if q:
        rx = {"$regex": escape_regex(q.strip()), "$options": "i"}
        query["$or"] = [{"name": rx}, {"email": rx}, {"phone": rx}, {"course_interest": rx}, {"location": rx}]
    if classification:
        query["score.classification"] = classification
    if status:
        query["status"] = status
    if assigned == "me":
        query["assigned_to.id"] = user["_id"]
    elif assigned == "unassigned":
        query["assigned_to"] = None
    order = [("score.total", -1), ("last_contact_at", -1)] if sort == "score" else [("last_contact_at", -1)]
    db = get_db()
    total = await db.leads.count_documents(query)
    items = await db.leads.find(query).sort(order).skip((page - 1) * limit).limit(limit).to_list(limit)
    return {"items": [lead_summary(x) for x in items], **_page(total, page, limit)}


async def _lead(lead_id: str) -> dict:
    lead = await get_db().leads.find_one({"_id": oid(lead_id, "Lead")})
    if not lead:
        raise not_found("Lead")
    return lead


@router.get("/leads/{lead_id}")
async def lead_detail(lead_id: str, _: dict = Depends(require_staff)):
    db = get_db()
    lead = await _lead(lead_id)
    convs = await db.conversations.find({"lead_id": lead["_id"]}).sort("started_at", -1).to_list(50)
    appts = await db.appointments.find({"lead_id": lead["_id"]}).sort("starts_at", -1).to_list(50)
    msgs = await db.outbound_messages.find({"lead_id": lead["_id"]}).sort("created_at", -1).to_list(50)
    return {
        "lead": lead_out(lead),
        "conversations": [conversation_summary(c, lead.get("name")) for c in convs],
        "appointments": [appointment_out(a) for a in appts],
        "messages": [message_out(m) for m in msgs],
    }


class LeadPatch(ProfilePatch):
    status: LeadStatus | None = None
    assigned_to: str | None = None  # user id, or null to unassign


def _demo_scope(user: dict, lead: dict) -> None:
    if is_demo_account(user) and not lead.get("demo"):
        raise demo_read_only("change a real student's lead")


@router.patch("/leads/{lead_id}")
async def update_lead(lead_id: str, body: LeadPatch, user: dict = Depends(require_staff)):
    db = get_db()
    lead = await _lead(lead_id)
    _demo_scope(user, lead)
    values = body.model_dump(exclude_unset=True)
    update: dict = {}
    if "status" in values:
        if values["status"] is None:
            raise ApiError(422, "invalid_status", "Status can't be empty.", {"status": "Required"})
        update["status"] = values.pop("status")
    if "assigned_to" in values:
        target = values.pop("assigned_to")
        if target:
            staff = await db.users.find_one(
                {"_id": oid(target, "Counsellor"), "role": {"$in": ["counsellor", "admin"]}}
            )
            if not staff:
                raise ApiError(422, "invalid_assignee", "Assign the lead to a counsellor or admin.")
            update["assigned_to"] = {"id": staff["_id"], "name": staff["name"]}
        else:
            update["assigned_to"] = None
    if values:
        engine.merge_fields(lead, values, "confirmed", "counsellor")
        for k, v in values.items():
            if v in (None, "", []):
                lead[k] = [] if k == "target_countries" else None
                lead["field_meta"].pop(k, None)
        lead["score"] = score_lead(lead, lead.get("flags"), 0, await engine.has_booked_appointment(db, lead))
        update.update({k: lead.get(k) for k in values}, field_meta=lead["field_meta"], score=lead["score"])
    if update:
        await db.leads.update_one({"_id": lead["_id"]}, {"$set": update})
        lead.update(update)
    return lead_out(lead)


class NoteIn(BaseModel):
    text: str = Field(min_length=1, max_length=2000)


@router.post("/leads/{lead_id}/notes", status_code=201)
async def add_note(lead_id: str, body: NoteIn, user: dict = Depends(require_staff)):
    lead = await _lead(lead_id)
    _demo_scope(user, lead)
    note = {
        "id": secrets.token_hex(6),
        "text": body.text.strip(),
        "author": {"id": user["_id"], "name": user["name"]},
        "at": now(),
    }
    await get_db().leads.update_one({"_id": lead["_id"]}, {"$push": {"notes": note}})
    lead.setdefault("notes", []).append(note)
    return lead_out(lead)


class OutboundIn(BaseModel):
    body: str = Field(min_length=1, max_length=1000)


@router.post("/leads/{lead_id}/messages", status_code=201)
async def message_lead(lead_id: str, body: OutboundIn, _: dict = Depends(require_staff_writer)):
    db = get_db()
    lead = await _lead(lead_id)
    if not lead.get("phone"):
        raise ApiError(422, "no_phone", "This lead has no phone number to message.")
    status, error = await integrations.send_whatsapp(lead["phone"], body.body.strip())
    msg = {
        "lead_id": lead["_id"],
        "lead_name": lead.get("name"),
        "channel": "whatsapp",
        "kind": "counsellor_message",
        "body": body.body.strip(),
        "status": status,
        "error": error,
        "created_at": now(),
    }
    msg["_id"] = (await db.outbound_messages.insert_one(msg)).inserted_id
    if status == "sent" and lead.get("status") == "new":
        await db.leads.update_one({"_id": lead["_id"]}, {"$set": {"status": "contacted"}})
    return message_out(msg)


# ── Conversations ───────────────────────────────────────────────────────
@router.get("/conversations")
async def conversations(
    status: Literal["active", "completed"] | None = None,
    channel: Literal["web", "phone"] | None = None,
    page: int = Query(1, ge=1),
    limit: int = Query(20, ge=1, le=100),
    _: dict = Depends(require_staff),
):
    db = get_db()
    query = {k: v for k, v in (("status", status), ("channel", channel)) if v}
    total = await db.conversations.count_documents(query)
    convs = (
        await db.conversations.find(query).sort("started_at", -1).skip((page - 1) * limit).limit(limit).to_list(limit)
    )
    names = {
        x["_id"]: x.get("name")
        async for x in db.leads.find({"_id": {"$in": [c["lead_id"] for c in convs]}}, {"name": 1})
    }
    return {"items": [conversation_summary(c, names.get(c["lead_id"])) for c in convs], **_page(total, page, limit)}


async def _conversation(conv_id: str) -> dict:
    conv = await get_db().conversations.find_one({"_id": oid(conv_id, "Conversation")})
    if not conv:
        raise not_found("Conversation")
    return conv


@router.get("/conversations/{conv_id}")
async def conversation(conv_id: str, _: dict = Depends(require_staff)):
    conv = await _conversation(conv_id)
    return conversation_out(conv, await get_db().leads.find_one({"_id": conv["lead_id"]}))


@router.post("/conversations/{conv_id}/brief")
async def regenerate_brief(conv_id: str, _: dict = Depends(require_staff)):
    db = get_db()
    conv = await _conversation(conv_id)
    lead = await db.leads.find_one({"_id": conv["lead_id"]})
    if conv["status"] == "active":
        conv = await engine.end_conversation(db, conv)
    else:
        brief = await engine.build_brief(db, conv, lead)
        await db.conversations.update_one({"_id": conv["_id"]}, {"$set": {"brief": brief}})
        conv["brief"] = brief
    return conversation_out(conv, await db.leads.find_one({"_id": conv["lead_id"]}))


@router.get("/live/ticket")
async def live_ticket(user: dict = Depends(require_staff)):
    """A one-minute ticket for the live WebSocket, for when the web app and API are on different origins
    (a cross-site socket doesn't carry the session cookie)."""
    return {"ticket": create_purpose_token("live", 60, sub=str(user["_id"]))}


@router.websocket("/live")
async def live_feed(ws: WebSocket):
    ticket = ws.query_params.get("ticket")
    user = await (user_from_ticket(ticket) if ticket else user_from_token(ws.cookies.get(COOKIE_NAME)))
    origin = ws.headers.get("origin")
    if settings.is_production and origin and origin.rstrip("/") not in (settings.public_url, settings.app_url):
        await ws.close(code=4403)
        return
    if not user or user.get("role") not in ("counsellor", "admin"):
        await ws.close(code=4401)
        return
    await ws.accept()
    queue = live.subscribe()
    try:
        await ws.send_json({"type": "hello", "at": iso(now())})
        while True:
            try:
                event = await asyncio.wait_for(queue.get(), timeout=25)
            except TimeoutError:
                event = {"type": "ping", "at": iso(now())}  # keeps proxies from closing idle sockets
            await ws.send_json(event)
    except (WebSocketDisconnect, RuntimeError):
        pass
    finally:
        live.unsubscribe(queue)


# ── Knowledge base ──────────────────────────────────────────────────────
@router.get("/kb/gaps")
async def gaps(status: Literal["open", "answered", "dismissed"] = "open", _: dict = Depends(require_staff)):
    items = (
        await get_db().kb_gaps.find({"status": status}).sort([("occurrences", -1), ("last_seen_at", -1)]).to_list(200)
    )
    return {"items": [gap_out(g) for g in items]}


async def reload_custom_entries(db) -> None:
    retrieval.set_custom_entries(await db.kb_entries.find({}).to_list(5000))


class GapAnswerIn(BaseModel):
    answer: str = Field(min_length=10, max_length=4000)
    title: str | None = Field(None, max_length=160)


@router.post("/kb/gaps/{gap_id}/answer")
async def answer_gap(gap_id: str, body: GapAnswerIn, user: dict = Depends(require_staff_writer)):
    db = get_db()
    gap = await db.kb_gaps.find_one({"_id": oid(gap_id, "Gap")})
    if not gap:
        raise not_found("Gap")
    if gap["status"] != "open":
        raise ApiError(409, "gap_closed", "This question has already been handled.")
    entry = {
        "title": (body.title or gap["question"]).strip(),
        "text": body.answer.strip(),
        "tags": ["gap"],
        "author": {"id": user["_id"], "name": user["name"]},
        "source_gap_id": gap["_id"],
        "created_at": now(),
    }
    await db.kb_entries.insert_one(entry)
    await db.kb_gaps.update_one(
        {"_id": gap["_id"]},
        {"$set": {"status": "answered", "answer": entry["text"], "answered_at": now(), "answered_by": user["_id"]}},
    )
    await reload_custom_entries(db)
    gap.update(status="answered", answer=entry["text"])
    return gap_out(gap)


@router.post("/kb/gaps/{gap_id}/dismiss")
async def dismiss_gap(gap_id: str, user: dict = Depends(require_staff_writer)):
    db = get_db()
    gap = await db.kb_gaps.find_one({"_id": oid(gap_id, "Gap")})
    if not gap:
        raise not_found("Gap")
    await db.kb_gaps.update_one(
        {"_id": gap["_id"]}, {"$set": {"status": "dismissed", "dismissed_by": user["_id"], "dismissed_at": now()}}
    )
    gap["status"] = "dismissed"
    return gap_out(gap)


@router.get("/kb/entries")
async def entries(_: dict = Depends(require_staff)):
    items = await get_db().kb_entries.find({}).sort("created_at", -1).to_list(500)
    return {"items": [entry_out(e) for e in items]}


class EntryIn(BaseModel):
    title: str = Field(min_length=3, max_length=160)
    text: str = Field(min_length=10, max_length=4000)
    tags: list[str] = Field(default_factory=list, max_length=10)


@router.post("/kb/entries", status_code=201)
async def create_entry(body: EntryIn, user: dict = Depends(require_staff_writer)):
    db = get_db()
    entry = {
        "title": body.title.strip(),
        "text": body.text.strip(),
        "tags": [t.strip().lower()[:30] for t in body.tags if t.strip()],
        "author": {"id": user["_id"], "name": user["name"]},
        "created_at": now(),
    }
    entry["_id"] = (await db.kb_entries.insert_one(entry)).inserted_id
    await reload_custom_entries(db)
    return entry_out(entry)


@router.delete("/kb/entries/{entry_id}", status_code=204)
async def delete_entry(entry_id: str, _: dict = Depends(require_staff_writer)):
    db = get_db()
    result = await db.kb_entries.delete_one({"_id": oid(entry_id, "Entry")})
    if not result.deleted_count:
        raise not_found("Entry")
    await reload_custom_entries(db)
    return Response(status_code=204)


@router.get("/kb/search")
async def kb_search(q: str = Query(min_length=2, max_length=300), _: dict = Depends(require_staff)):
    intent, confidence = classify_intent(q)
    hits = retrieval.search(q, k=6, intent=intent)
    return {
        "intent": intent,
        "intent_confidence": confidence,
        "threshold": settings.RETRIEVAL_MIN_SCORE,
        "answerable": bool(hits) and hits[0].score >= settings.RETRIEVAL_MIN_SCORE,
        "results": [
            {
                "id": h.chunk.id,
                "title": h.chunk.title,
                "source_type": h.chunk.source_type,
                "country": h.chunk.country,
                "score": h.score,
                "text": h.chunk.text[:600],
            }
            for h in hits
        ],
    }


# ── Analytics ────────────────────────────────────────────────────────────
@router.get("/analytics")
async def analytics(days: int = Query(30, ge=7, le=180), _: dict = Depends(require_staff)):
    db = get_db()
    since = ist_midnight(days - 1)

    async def agg(coll, pipeline):
        return await (await coll.aggregate(pipeline)).to_list(1000)

    day = {"$dateToString": {"format": "%Y-%m-%d", "date": "$d", "timezone": "Asia/Kolkata"}}
    conv_days = {
        r["_id"]: r["n"]
        for r in await agg(
            db.conversations,
            [
                {"$match": {"started_at": {"$gte": since}}},
                {"$project": {"d": "$started_at"}},
                {"$group": {"_id": day, "n": {"$sum": 1}}},
            ],
        )
    }
    lead_days = {
        r["_id"]: r["n"]
        for r in await agg(
            db.leads,
            [
                {"$match": {"created_at": {"$gte": since}}},
                {"$project": {"d": "$created_at"}},
                {"$group": {"_id": day, "n": {"$sum": 1}}},
            ],
        )
    }
    dates = [(since.astimezone(IST) + timedelta(days=i)).strftime("%Y-%m-%d") for i in range(days)]
    daily = [{"date": d, "conversations": conv_days.get(d, 0), "leads": lead_days.get(d, 0)} for d in dates]

    cls = {
        r["_id"]: r["n"] for r in await agg(db.leads, [{"$group": {"_id": "$score.classification", "n": {"$sum": 1}}}])
    }
    status = {r["_id"]: r["n"] for r in await agg(db.leads, [{"$group": {"_id": "$status", "n": {"$sum": 1}}}])}
    stages = ["new", "contacted", "qualified", "applying", "enrolled"]
    # Funnel: everyone who reached a stage or beyond.
    funnel = [{"stage": s, "count": sum(status.get(x, 0) for x in stages[i:])} for i, s in enumerate(stages)]
    intents = await agg(
        db.conversations,
        [
            {"$match": {"started_at": {"$gte": since}}},
            {"$unwind": "$turns"},
            {"$match": {"turns.role": "user", "turns.intent": {"$nin": [None, "other", "greeting"]}}},
            {"$group": {"_id": "$turns.intent", "n": {"$sum": 1}}},
            {"$sort": {"n": -1}},
            {"$limit": 10},
        ],
    )
    countries = await agg(
        db.leads,
        [
            {"$unwind": "$target_countries"},
            {"$group": {"_id": "$target_countries", "n": {"$sum": 1}}},
            {"$sort": {"n": -1}},
        ],
    )
    channels = {
        r["_id"]: r["n"]
        for r in await agg(
            db.conversations,
            [{"$match": {"started_at": {"$gte": since}}}, {"$group": {"_id": "$channel", "n": {"$sum": 1}}}],
        )
    }
    grounding = await agg(
        db.conversations,
        [
            {"$match": {"started_at": {"$gte": since}}},
            {"$unwind": "$turns"},
            {"$match": {"turns.role": "assistant", "turns.grounded": {"$in": [True, False]}}},
            {"$group": {"_id": "$turns.grounded", "n": {"$sum": 1}}},
        ],
    )
    g = {r["_id"]: r["n"] for r in grounding}
    asked = g.get(True, 0) + g.get(False, 0)
    avg = await agg(db.leads, [{"$group": {"_id": None, "avg": {"$avg": "$score.total"}}}])
    return {
        "days": days,
        "daily": daily,
        "classification": {"hot": cls.get("Hot", 0), "warm": cls.get("Warm", 0), "cold": cls.get("Cold", 0)},
        "funnel": funnel,
        "lost": status.get("lost", 0),
        "intents": [{"intent": r["_id"], "count": r["n"]} for r in intents],
        "countries": [{"country": r["_id"], "count": r["n"]} for r in countries],
        "channels": {"phone": channels.get("phone", 0), "web": channels.get("web", 0)},
        "gap_rate": round(g.get(False, 0) / asked, 3) if asked else 0.0,
        "questions_answered": asked,
        "avg_score": round(avg[0]["avg"], 1) if avg and avg[0]["avg"] is not None else 0,
    }


# ── Messages & team ─────────────────────────────────────────────────────
@router.get("/messages")
async def messages(page: int = Query(1, ge=1), limit: int = Query(30, ge=1, le=100), _: dict = Depends(require_staff)):
    db = get_db()
    total = await db.outbound_messages.count_documents({})
    items = (
        await db.outbound_messages.find({}).sort("created_at", -1).skip((page - 1) * limit).limit(limit).to_list(limit)
    )
    return {
        "items": [message_out(m) for m in items],
        **_page(total, page, limit),
        "whatsapp_configured": integrations.whatsapp_configured(),
    }


# ── Site settings ───────────────────────────────────────────────────────
# ponytail: the toggle lives in this process's settings, which is right for the single uvicorn worker the
# Dockerfile runs; with several workers or instances, read it from the database per request instead.
async def load_site_settings(db) -> None:
    """A demo-mode choice saved from the console outlives restarts and overrides the DEMO_MODE env default."""
    doc = await db.site_settings.find_one({"_id": "site"})
    if doc and "demo_mode" in doc:
        settings.DEMO_MODE = doc["demo_mode"]


async def ensure_demo_data(db) -> bool:
    """Create the demo accounts and sample students if they're missing. False if the seed refused."""
    from scripts.seed import seed_demo, seed_staff  # noqa: PLC0415 - only needed when demo mode turns on

    try:
        await seed_demo(db, await seed_staff(db))
    except SystemExit as e:  # the seed refuses to run without SEED_ADMIN_PASSWORD in production
        logger.error("Demo data not created: {}", e)
        return False
    await reload_custom_entries(db)
    return True


class DemoModeIn(BaseModel):
    enabled: bool


@router.put("/site/demo-mode")
async def set_demo_mode(body: DemoModeIn, user: dict = Depends(require_admin)):
    db = get_db()
    if body.enabled and not await ensure_demo_data(db):
        raise ApiError(503, "demo_seed_failed", "The demo accounts couldn't be created. Check the server log.")
    await db.site_settings.update_one(
        {"_id": "site"},
        {"$set": {"demo_mode": body.enabled, "updated_at": now(), "updated_by": user["_id"]}},
        upsert=True,
    )
    settings.DEMO_MODE = body.enabled
    if not body.enabled:  # sign out anyone still in a shared account, or they'd keep it without the demo limits
        await db.users.update_many({"email": {"$in": list(DEMO_ACCOUNTS.values())}}, {"$inc": {"session_version": 1}})
    return {"demo_mode": body.enabled}


@router.get("/team")
async def team(_: dict = Depends(require_staff)):
    db = get_db()
    staff = await db.users.find({"role": {"$in": ["counsellor", "admin"]}}).sort("name", 1).to_list(200)
    loads = {
        r["_id"]: r["n"]
        async for r in await db.leads.aggregate([{"$group": {"_id": "$assigned_to.id", "n": {"$sum": 1}}}])
    }
    return {
        "items": [
            {**public_user(u), "active": u.get("active", True), "assigned_leads": loads.get(u["_id"], 0)} for u in staff
        ]
    }


class StaffIn(BaseModel):
    name: str = Field(min_length=2, max_length=80)
    email: EmailStr
    password: str = Field(min_length=10, max_length=128)
    role: Literal["counsellor", "admin"] = "counsellor"


@router.post("/team", status_code=201)
async def add_staff(body: StaffIn, _: dict = Depends(require_admin)):
    user = {
        "name": body.name.strip(),
        "email": body.email.lower(),
        "password_hash": hash_password(body.password),
        "role": body.role,
        "phone": None,
        "phone_verified": False,
        "active": True,
        "created_at": now(),
    }
    try:
        user["_id"] = (await get_db().users.insert_one(user)).inserted_id
    except DuplicateKeyError as e:
        raise ApiError(409, "email_taken", "Someone already uses that email.", {"email": "Already registered"}) from e
    return {**public_user(user), "active": True, "assigned_leads": 0}


class StaffPatch(BaseModel):
    active: bool


@router.patch("/team/{user_id}")
async def update_staff(user_id: str, body: StaffPatch, admin: dict = Depends(require_admin)):
    db = get_db()
    target = await db.users.find_one({"_id": oid(user_id, "User"), "role": {"$in": ["counsellor", "admin"]}})
    if not target:
        raise not_found("User")
    if target["_id"] == admin["_id"] and not body.active:
        raise ApiError(409, "cannot_deactivate_self", "You can't deactivate your own account.")
    await db.users.update_one({"_id": target["_id"]}, {"$set": {"active": body.active}})
    target["active"] = body.active
    return {**public_user(target), "active": body.active}
