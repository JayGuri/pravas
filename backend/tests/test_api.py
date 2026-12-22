"""HTTP API tests against a real (test) MongoDB, in deterministic rules mode (no LLM configured)."""

from __future__ import annotations

import asyncio
from datetime import date, datetime, timedelta, timezone

import pytest
from twilio.request_validator import RequestValidator

from app.ai import engine
from app.config import settings
from tests.conftest import PASSWORD, login, make_user

IST = timezone(timedelta(hours=5, minutes=30))


def next_slot(days_ahead: int = 2, hour: int = 11) -> datetime:
    day = date.today() + timedelta(days=days_ahead)
    while day.weekday() == 6:  # no Sunday slots
        day += timedelta(days=1)
    return datetime(day.year, day.month, day.day, hour, tzinfo=IST)


# ── Health & errors ──────────────────────────────────────────────────────
async def test_health_and_readiness(client):
    assert (await client.get("/api/health")).json()["status"] == "ok"
    ready = (await client.get("/api/health/ready")).json()
    assert ready["checks"]["mongodb"] == "ok"
    assert ready["kb"]["chunks"] > 300


async def test_unknown_api_route_uses_error_envelope(client):
    r = await client.get("/api/nope")
    assert r.status_code == 404 and r.json()["error"]["code"] == "not_found"
    assert r.headers["x-request-id"]


# ── Auth ────────────────────────────────────────────────────────────────
async def test_signup_login_me_logout(client):
    r = await client.post(
        "/api/auth/signup", json={"name": "Riya Shah", "email": "Riya@Example.com", "password": "longenough1"}
    )
    assert r.status_code == 201
    cookie = r.headers["set-cookie"]
    assert "pravas_session=" in cookie and "HttpOnly" in cookie and "samesite=lax" in cookie.lower()
    assert (await client.get("/api/auth/me")).json()["user"]["email"] == "riya@example.com"

    dup = await client.post(
        "/api/auth/signup", json={"name": "Riya", "email": "riya@example.com", "password": "longenough1"}
    )
    assert dup.status_code == 409 and dup.json()["error"]["fields"]["email"]

    assert (await client.post("/api/auth/logout")).status_code == 204
    assert (await client.get("/api/auth/me")).status_code == 401
    assert (
        await client.post("/api/auth/login", json={"email": "riya@example.com", "password": "longenough1"})
    ).status_code == 200


async def test_signup_keeps_an_unverified_phone(client):
    r = await client.post(
        "/api/auth/signup",
        json={"name": "Dev Rao", "email": "dev@example.com", "password": "longenough1", "phone": "98765 11111"},
    )
    assert r.status_code == 201
    user = r.json()["user"]
    assert (user["phone"], user["pending_phone"], user["phone_verified"]) == (None, "+919876511111", False)
    profile = await client.get("/api/me/profile")  # an unverified number never reaches the lead
    assert profile.status_code == 200
    from app.db import get_db

    assert (await get_db().leads.find_one({}))["phone"] is None
    bad = await client.post(
        "/api/auth/signup",
        json={"name": "Dev Rao", "email": "dev2@example.com", "password": "longenough1", "phone": "12"},
    )
    assert bad.status_code == 422 and bad.json()["error"]["fields"]["phone"]


async def test_staff_cannot_use_student_endpoints(staff_client, db):
    assert (await staff_client.get("/api/me/profile")).status_code == 403
    assert (await staff_client.post("/api/chat/conversations")).status_code == 403
    assert await db.leads.count_documents({}) == 0


async def test_deactivation_ends_existing_sessions(staff_client, admin_client, counsellor):
    assert (await staff_client.get("/api/console/overview")).status_code == 200
    await admin_client.patch(f"/api/console/team/{counsellor['_id']}", json={"active": False})
    assert (await staff_client.get("/api/console/overview")).status_code == 401


async def test_ics_strips_injected_lines(client, student, counsellor):
    r = await client.post(
        "/api/appointments",
        json={"starts_at": next_slot().isoformat(), "topic": "Visa\r\nATTENDEE:mailto:evil@example.com"},
    )
    ics = (await client.get(f"/api/appointments/{r.json()['id']}/ics")).text
    assert "\r\nATTENDEE" not in ics and all(not line.startswith("ATTENDEE") for line in ics.splitlines())


async def test_phone_greeting_does_not_reveal_a_known_caller(client, db):
    from app.ai.engine import new_lead

    lead = new_lead(phone="+919833333333")
    lead.update(name="Aarav Mehta", course_interest="MSc Data Science")
    await db.leads.insert_one(lead)
    r = await client.post("/webhooks/twilio/language", data={"Digits": "1", "From": "+919833333333", "CallSid": "CA9"})
    assert "Aarav" not in r.text and "Data Science" not in r.text


async def test_validation_errors_name_fields(client):
    r = await client.post("/api/auth/signup", json={"name": "R", "email": "not-an-email", "password": "short"})
    assert r.status_code == 422
    assert {"name", "email", "password"} <= set(r.json()["error"]["fields"])


async def test_login_is_rate_limited_and_hides_which_part_was_wrong(client, db):
    await make_user(db, "student", "x@pravas.example")
    for _ in range(10):
        r = await client.post("/api/auth/login", json={"email": "x@pravas.example", "password": "wrong"})
        assert r.status_code == 401 and r.json()["error"]["code"] == "invalid_credentials"
    r = await client.post("/api/auth/login", json={"email": "x@pravas.example", "password": PASSWORD})
    assert r.status_code == 429 and r.headers.get("retry-after")


async def test_deactivated_staff_cannot_sign_in(client, db):
    await make_user(db, "counsellor", "gone@pravas.example", active=False)
    r = await client.post("/api/auth/login", json={"email": "gone@pravas.example", "password": PASSWORD})
    assert r.status_code == 401


async def test_phone_verification_dev_fallback_links_call_history(client, student, db, monkeypatch):
    # A caller phoned before signing up; verifying that number attaches the call lead to the account.
    await client.post("/webhooks/twilio/language", data={"Digits": "1", "From": "+919876543210", "CallSid": "CA1"})
    assert await db.leads.count_documents({"phone": "+919876543210"}) == 1

    assert (await client.post("/api/auth/phone/start", json={"phone": "98765 43210"})).status_code == 503  # test env
    monkeypatch.setattr(settings, "ENV", "development")
    start = (await client.post("/api/auth/phone/start", json={"phone": "98765 43210"})).json()
    assert start["channel"] == "dev" and len(start["dev_code"]) == 6
    bad = await client.post("/api/auth/phone/verify", json={"phone": "9876543210", "code": "000000"})
    assert bad.status_code == 400
    ok = await client.post("/api/auth/phone/verify", json={"phone": "9876543210", "code": start["dev_code"]})
    assert ok.status_code == 200 and ok.json()["user"]["phone_verified"]
    leads = await db.leads.find({}).to_list(10)
    assert len(leads) == 1 and leads[0]["user_id"] == student["_id"] and leads[0]["phone"] == "+919876543210"
    assert await db.conversations.count_documents({"lead_id": leads[0]["_id"]}) == 1


# ── Student: profile, chat, recommendations ──────────────────────────────
async def test_profile_patch_is_confirmed_and_rescored(client, student):
    r = await client.patch(
        "/api/me/profile",
        json={
            "course_interest": "MSc Data Science",
            "target_countries": ["UK"],
            "budget_lakh": 35,
            "intake": "september 2027",
        },
    )
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["profile"]["intake"] == "September 2027"
    assert body["profile"]["field_meta"]["budget_lakh"]["confidence"] == "confirmed"
    assert body["score"]["total"] > 0 and body["score"]["reasons"]
    bad = await client.patch("/api/me/profile", json={"target_countries": ["Mars"], "gpa_percent": 300})
    assert bad.status_code == 422 and {"target_countries.0", "gpa_percent"} & set(bad.json()["error"]["fields"])


async def test_chat_flow_extracts_answers_logs_gaps_and_briefs(client, student, db):
    conv = (await client.post("/api/chat/conversations", json={"language": "en-IN"})).json()
    assert conv["turns"][0]["role"] == "assistant" and conv["status"] == "active"
    url = f"/api/chat/conversations/{conv['id']}/messages"

    r = (
        await client.post(
            url,
            json={
                "text": "I'm Aarav from Pune, I want an MSc in Data Science in the UK for "
                "September 2027 and my budget is 35 lakhs"
            },
        )
    ).json()
    assert {"location", "course_interest", "target_countries", "intake", "budget_lakh"} <= set(r["updated_fields"])
    assert r["score"]["total"] >= 40 and r["turn"]["provider"] == "rules"
    assert "MSc Data Science" in r["turn"]["text"]  # acknowledges what it understood

    r = (await client.post(url, json={"text": "Can I work part time while studying in the UK?"})).json()
    assert r["turn"]["grounded"] is True and r["turn"]["sources"]
    assert "20 hours" in r["turn"]["text"]

    r = (await client.post(url, json={"text": "Can I take my pet dog with me?"})).json()
    assert r["turn"]["grounded"] is False and "counsellor" in r["turn"]["text"].lower()
    assert await db.kb_gaps.count_documents({"status": "open"}) == 1

    ended = (await client.post(f"/api/chat/conversations/{conv['id']}/end")).json()
    assert ended["status"] == "completed"
    brief = ended["brief"]
    assert brief["generated_by"] == "rules" and brief["summary"] and brief["key_facts"]
    assert not {"headline", "objections", "recommended_actions", "sentiment"} & set(brief)  # staff only
    assert (await client.post(url, json={"text": "hello?"})).status_code == 409

    history = (await client.get("/api/me/conversations")).json()["items"]
    assert len(history) == 1 and history[0]["turn_count"] == 7


async def test_conversations_are_private(client, student, db):
    conv = (await client.post("/api/chat/conversations")).json()
    other = await make_user(db, "student", "other@pravas.example")
    await login(client, other["email"])
    assert (await client.get(f"/api/me/conversations/{conv['id']}")).status_code == 404
    assert (await client.post(f"/api/chat/conversations/{conv['id']}/messages", json={"text": "hi"})).status_code == 404
    assert (await client.get("/api/me/conversations/not-an-id")).status_code == 404


async def test_empty_messages_are_rejected(client, student):
    conv = (await client.post("/api/chat/conversations")).json()
    r = await client.post(f"/api/chat/conversations/{conv['id']}/messages", json={"text": "   "})
    assert r.status_code == 422


async def test_recommendations_follow_the_profile(client, student):
    await client.patch(
        "/api/me/profile",
        json={
            "course_interest": "MSc Data Science",
            "field": "Data Science",
            "target_countries": ["Ireland"],
            "gpa_percent": 75,
            "education_level": "Postgraduate",
            "budget_lakh": 30,
        },
    )
    rec = (await client.get("/api/me/recommendations")).json()
    assert rec["universities"] and all(u["country"] == "Ireland" for u in rec["universities"])
    assert all(u["estimate"]["total_inr"] > 0 for u in rec["universities"])
    assert rec["next_steps"][0]["priority"] == "high"


# ── Appointments ────────────────────────────────────────────────────────
async def test_booking_lifecycle(client, student, counsellor, db):
    slot = next_slot()
    day = (await client.get("/api/appointments/slots", params={"date": slot.date().isoformat()})).json()
    assert day["counsellors"] == 1 and len(day["slots"]) == 16
    assert any(s["available"] for s in day["slots"])

    r = await client.post(
        "/api/appointments", json={"starts_at": slot.isoformat(), "mode": "video", "topic": "Shortlist review"}
    )
    assert r.status_code == 201, r.text
    appt = r.json()
    assert appt["meeting_link"].startswith("https://meet.jit.si/") and appt["counsellor"]["name"] == "Arjun Desai"

    again = await client.post("/api/appointments", json={"starts_at": slot.isoformat()})
    assert again.status_code == 409
    day = (await client.get("/api/appointments/slots", params={"date": slot.date().isoformat()})).json()
    assert not next(
        s
        for s in day["slots"]
        if s["starts_at"].startswith(slot.astimezone(IST).date().isoformat())
        and datetime.fromisoformat(s["starts_at"]) == slot
    )["available"]

    ics = await client.get(f"/api/appointments/{appt['id']}/ics")
    assert ics.headers["content-type"].startswith("text/calendar") and "BEGIN:VEVENT" in ics.text

    lead = await db.leads.find_one({"user_id": student["_id"]})
    assert any("booked" in r for r in lead["score"]["reasons"])
    cancelled = (await client.post(f"/api/appointments/{appt['id']}/cancel")).json()
    assert cancelled["status"] == "cancelled"
    assert (await client.post(f"/api/appointments/{appt['id']}/cancel")).status_code == 409
    assert (await client.get("/api/appointments")).json()["items"][0]["status"] == "cancelled"


async def test_booking_rules(client, student, counsellor):
    off_grid = next_slot().replace(minute=10)
    assert (await client.post("/api/appointments", json={"starts_at": off_grid.isoformat()})).status_code == 422
    phone = await client.post("/api/appointments", json={"starts_at": next_slot().isoformat(), "mode": "phone"})
    assert phone.json()["error"]["code"] == "phone_required"
    past = await client.get("/api/appointments/slots", params={"date": "2020-01-01"})
    assert past.status_code == 422


async def test_a_full_slot_is_unavailable_to_others(client, student, counsellor, db):
    slot = next_slot(hour=12)
    assert (await client.post("/api/appointments", json={"starts_at": slot.isoformat()})).status_code == 201
    other = await make_user(db, "student", "late@pravas.example")
    await login(client, other["email"])
    r = await client.post("/api/appointments", json={"starts_at": slot.isoformat()})
    assert r.status_code == 409 and r.json()["error"]["code"] == "slot_taken"


async def test_staff_cannot_book(staff_client):
    r = await staff_client.post("/api/appointments", json={"starts_at": next_slot().isoformat()})
    assert r.status_code == 403


# ── Catalog ─────────────────────────────────────────────────────────────
async def test_catalog(client):
    unis = (await client.get("/api/catalog/universities", params={"country": "Ireland"})).json()["items"]
    assert unis and all(u["country"] == "Ireland" for u in unis)
    ucl = (await client.get("/api/catalog/universities/ucl")).json()
    assert ucl["courses"] and "scholarships" in ucl
    assert (await client.get("/api/catalog/universities/hogwarts")).status_code == 404
    assert (await client.get("/api/catalog/scholarships", params={"funding": "full"})).json()["items"]
    assert any(c["city"] == "London" for c in (await client.get("/api/catalog/cities")).json()["items"])
    fx = (await client.get("/api/catalog/fx")).json()
    assert {"GBP", "EUR", "AED"} <= set(fx["rates"])
    est = await client.post("/api/catalog/estimate", json={"university_id": "ucl", "course_name": "MSc Data Science"})
    assert est.status_code == 200 and est.json()["total_inr"] > 0
    bad = await client.post("/api/catalog/estimate", json={"university_id": "ucl", "course_name": "BA Basket Weaving"})
    assert bad.status_code == 422


async def test_visitors_can_ask_priya_without_an_account(client, db):
    async def ask(q):
        return await client.post("/api/catalog/ask", json={"question": q})

    r = (await ask("Can I work part time on a UK student visa?")).json()
    assert r["grounded"] is True and r["sources"] and "20 hours" in r["answer"]
    r = (await ask("I have 72% and want an MSc in Data Science in Ireland, budget 30 lakh")).json()
    assert r["profile"]["gpa_percent"] == 72 and r["profile"]["budget_lakh"] == 30 and r["budget_check"]
    r = (await ask("Who won the cricket world cup?")).json()
    assert r["grounded"] is False and not r["sources"] and "won't guess" in r["answer"]
    assert (await ask("  a ")).status_code == 422
    # Nothing a visitor types is stored.
    assert not await db.leads.count_documents({}) and not await db.kb_gaps.count_documents({})
    codes = [(await ask("How much is rent in Dublin?")).status_code for _ in range(30)]
    assert codes[0] == 200 and codes[-1] == 429


async def test_uncovered_questions_never_reach_the_model(client, student, monkeypatch):
    seen = []

    async def fake(system, messages, **kw):
        seen.append(messages[-1]["content"])
        return engine.llm.LLMResult("from the model", "fake", "fake-1")

    monkeypatch.setattr(engine.llm, "complete", fake)
    conv = (await client.post("/api/chat/conversations", json={"language": "en-IN"})).json()
    url = f"/api/chat/conversations/{conv['id']}/messages"
    covered = (await client.post(url, json={"text": "Can I work part time while studying in the UK?"})).json()
    uncovered = (await client.post(url, json={"text": "Can I take my pet dog with me?"})).json()
    assert covered["turn"]["text"] == "from the model"
    assert uncovered["turn"]["provider"] == "rules" and "guess" in uncovered["turn"]["text"]
    assert seen == ["Can I work part time while studying in the UK?"]


# ── Console ─────────────────────────────────────────────────────────────
async def test_console_requires_staff(client, student):
    assert (await client.get("/api/console/leads")).status_code == 403


async def test_console_lead_workflow(client, student, staff_client, counsellor, db):
    conv = (await client.post("/api/chat/conversations")).json()
    await client.post(
        f"/api/chat/conversations/{conv['id']}/messages",
        json={"text": "I'm Aarav from Pune, MSc Data Science in the UK, budget 35 lakhs"},
    )
    await client.post(f"/api/chat/conversations/{conv['id']}/end")

    listing = (await staff_client.get("/api/console/leads", params={"q": "aarav"})).json()
    assert listing["total"] == 1
    lead_id = listing["items"][0]["id"]
    assert (await staff_client.get("/api/console/leads", params={"q": ".*"})).json()["total"] == 0  # regex escaped

    full = (await staff_client.get(f"/api/console/leads/{lead_id}")).json()
    detail = full["lead"]
    assert len(full["conversations"]) == 1
    assert detail["course_interest"] == "MSc Data Science" and detail["assigned_to"]["name"] == "Arjun Desai"

    patched = (
        await staff_client.patch(f"/api/console/leads/{lead_id}", json={"status": "qualified", "gpa_percent": 78})
    ).json()
    assert patched["status"] == "qualified" and patched["field_meta"]["gpa_percent"]["source"] == "counsellor"
    assert (await staff_client.patch(f"/api/console/leads/{lead_id}", json={"status": "bogus"})).status_code == 422

    noted = (await staff_client.post(f"/api/console/leads/{lead_id}/notes", json={"text": "Call after 6pm"})).json()
    assert noted["notes"][-1]["author"]["name"] == "Arjun Desai"
    no_phone = await staff_client.post(f"/api/console/leads/{lead_id}/messages", json={"body": "Hi!"})
    assert no_phone.status_code == 422

    convs = (await staff_client.get("/api/console/conversations")).json()["items"]
    assert convs[0]["status"] == "completed"
    brief = (await staff_client.post(f"/api/console/conversations/{convs[0]['id']}/brief")).json()
    assert brief["brief"]["headline"]

    overview = (await staff_client.get("/api/console/overview")).json()
    assert overview["leads"]["total"] == 1 and overview["leads"]["assigned_to_me"] == 1
    analytics = (await staff_client.get("/api/console/analytics", params={"days": 7})).json()
    assert len(analytics["daily"]) == 7 and sum(d["conversations"] for d in analytics["daily"]) == 1


async def test_whatsapp_without_credentials_is_recorded_as_skipped(staff_client, db):
    from app.ai.engine import new_lead

    lead = new_lead(phone="+919800000001")
    lead["_id"] = (await db.leads.insert_one(lead)).inserted_id
    r = await staff_client.post(f"/api/console/leads/{lead['_id']}/messages", json={"body": "Hello from Pravas"})
    assert r.status_code == 201 and r.json()["status"] == "skipped"
    assert (await db.leads.find_one({"_id": lead["_id"]}))["status"] == "new"  # not "contacted": nothing was sent
    assert (await staff_client.get("/api/console/messages")).json()["items"][0]["body"] == "Hello from Pravas"


async def test_answering_a_gap_teaches_priya(client, student, staff_client):
    conv = (await client.post("/api/chat/conversations")).json()
    url = f"/api/chat/conversations/{conv['id']}/messages"
    question = "Can I bring my pet dog to Ireland?"
    assert (await client.post(url, json={"text": question})).json()["turn"]["grounded"] is False

    gap = (await staff_client.get("/api/console/kb/gaps")).json()["items"][0]
    answered = await staff_client.post(
        f"/api/console/kb/gaps/{gap['id']}/answer",
        json={
            "title": "Bringing a pet dog to Ireland",
            "answer": "Pets can travel to Ireland with a microchip, rabies vaccination and an EU pet passport or "
            "health certificate. Most student housing does not allow dogs, so check before you book.",
        },
    )
    assert answered.json()["status"] == "answered"
    assert (
        await staff_client.post(f"/api/console/kb/gaps/{gap['id']}/answer", json={"answer": "x" * 20})
    ).status_code == 409

    r = (await client.post(url, json={"text": "Can I bring my pet dog to Ireland?"})).json()
    assert r["turn"]["grounded"] is True and "microchip" in r["turn"]["text"]
    search = (await staff_client.get("/api/console/kb/search", params={"q": "pet dog Ireland"})).json()
    assert search["results"][0]["source_type"] == "custom"

    entries = (await staff_client.get("/api/console/kb/entries")).json()["items"]
    assert (await staff_client.delete(f"/api/console/kb/entries/{entries[0]['id']}")).status_code == 204
    r = (await client.post(url, json={"text": "Can I bring my pet dog to Ireland?"})).json()
    assert r["turn"]["grounded"] is False


async def test_team_management_is_admin_only(staff_client, admin_client, counsellor):
    new = {"name": "Kavya Rao", "email": "kavya@pravas.example", "password": "a-strong-pass-1"}
    assert (await staff_client.post("/api/console/team", json=new)).status_code == 403
    created = await admin_client.post("/api/console/team", json=new)
    assert created.status_code == 201
    assert (await admin_client.post("/api/console/team", json=new)).status_code == 409
    off = await admin_client.patch(f"/api/console/team/{created.json()['id']}", json={"active": False})
    assert off.json()["active"] is False
    team = (await staff_client.get("/api/console/team")).json()["items"]
    assert {m["email"] for m in team} >= {"kavya@pravas.example", "arjun@pravas.example"}


# ── Telephony ───────────────────────────────────────────────────────────
async def test_phone_call_end_to_end(client, db):
    menu = await client.post("/webhooks/twilio/voice", data={"From": "+919811111111", "CallSid": "CA42"})
    assert menu.headers["content-type"].startswith("application/xml") and "<Gather" in menu.text

    hello = await client.post(
        "/webhooks/twilio/language", data={"Digits": "2", "From": "+919811111111", "CallSid": "CA42"}
    )
    assert 'language="hi-IN"' in hello.text and 'input="speech"' in hello.text
    conv = await db.conversations.find_one({"external_id": "CA42"})
    assert conv["channel"] == "phone" and conv["language"] == "hi-IN"

    reprompt = await client.post("/webhooks/twilio/turn", data={"CallSid": "CA42", "SpeechResult": ""})
    assert "phir se" in reprompt.text

    turn = await client.post(
        "/webhooks/twilio/turn",
        data={"CallSid": "CA42", "SpeechResult": "mera naam Rohit hai, mujhe UK mein MSc Data Science karna hai"},
    )
    assert "<Gather" in turn.text
    lead = await db.leads.find_one({"phone": "+919811111111"})
    assert lead["name"] == "Rohit" and lead["course_interest"] == "MSc Data Science"

    bye = await client.post("/webhooks/twilio/turn", data={"CallSid": "CA42", "SpeechResult": "ok thank you bye"})
    assert "<Hangup" in bye.text
    for _ in range(50):  # the brief is written by a background task after the TwiML is returned
        conv = await db.conversations.find_one({"external_id": "CA42"})
        if conv["status"] == "completed":
            break
        await asyncio.sleep(0.05)
    assert conv["status"] == "completed" and conv["brief"]["headline"]


async def test_spoofed_caller_cannot_overwrite_or_hear_account_data(client, student, db, monkeypatch):
    await client.patch("/api/me/profile", json={"budget_lakh": 40})
    await db.users.update_one({"_id": student["_id"]}, {"$set": {"phone": "+919844444444", "phone_verified": True}})
    await db.leads.update_one({"user_id": student["_id"]}, {"$set": {"phone": "+919844444444"}})
    await client.post("/webhooks/twilio/language", data={"Digits": "1", "From": "+919844444444", "CallSid": "CA77"})
    r = await client.post("/webhooks/twilio/turn", data={"CallSid": "CA77", "SpeechResult": "my budget is 5 lakh"})
    assert "Aarav" not in r.text
    lead = await db.leads.find_one({"user_id": student["_id"]})
    assert lead["budget_lakh"] == 40  # the confirmed value survives
    await client.post("/webhooks/twilio/status", data={"CallSid": "CA77", "CallStatus": "completed"})
    conv = await db.conversations.find_one({"external_id": "CA77"})
    assert conv["status"] == "completed" and conv["brief"]["summary"]
    lead = await db.leads.find_one({"user_id": student["_id"]})
    assert not lead.get("memory_summary")  # the call's brief stays on the conversation


async def test_unknown_call_hangs_up_politely(client):
    r = await client.post("/webhooks/twilio/turn", data={"CallSid": "CA-unknown", "SpeechResult": "hello"})
    assert "<Hangup" in r.text


@pytest.fixture
def twilio_creds(monkeypatch):
    monkeypatch.setattr(settings, "TWILIO_ACCOUNT_SID", "AC" + "0" * 32)
    monkeypatch.setattr(settings, "TWILIO_AUTH_TOKEN", "test-auth-token")
    return "test-auth-token"


async def test_twilio_signature_is_enforced_when_configured(client, twilio_creds):
    form = {"From": "+919822222222", "CallSid": "CA7"}
    assert (await client.post("/webhooks/twilio/voice", data=form)).status_code == 403
    assert (
        await client.post("/webhooks/twilio/voice", data=form, headers={"X-Twilio-Signature": "forged"})
    ).status_code == 403
    url = settings.public_url.rstrip("/") + "/webhooks/twilio/voice"
    sig = RequestValidator(twilio_creds).compute_signature(url, form)
    ok = await client.post("/webhooks/twilio/voice", data=form, headers={"X-Twilio-Signature": sig})
    assert ok.status_code == 200 and "<Gather" in ok.text


async def test_telephony_refuses_unsigned_traffic_in_production_without_creds(client, monkeypatch):
    monkeypatch.setattr(settings, "ENV", "production")
    assert (await client.post("/webhooks/twilio/voice", data={"CallSid": "CA8"})).status_code == 503


async def test_first_dashboard_load_creates_one_lead(db, client, student):
    # The dashboard asks for the profile and recommendations at once; both create the lead on first use.
    results = await asyncio.gather(*(client.get(p) for p in ("/api/me/profile", "/api/me/recommendations") * 3))
    assert [r.status_code for r in results] == [200] * 6
    assert await db.leads.count_documents({"user_id": student["_id"]}) == 1


async def test_welcome_back_only_on_a_return_visit(db, client):
    await client.post(
        "/api/auth/signup", json={"name": "Kabir Shah", "email": "kabir@example.com", "password": "Sup3r-secret-pass"}
    )
    first = (await client.post("/api/chat/conversations", json={})).json()
    assert "Welcome back" not in first["turns"][0]["text"]
    second = (await client.post("/api/chat/conversations", json={})).json()
    assert second["turns"][0]["text"].startswith("Welcome back, Kabir!")
