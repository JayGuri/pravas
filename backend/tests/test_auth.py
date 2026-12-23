"""Account features: Google sign-in, password reset/change, account deletion, demo sign-in, live tickets."""

from __future__ import annotations

import json
from urllib.parse import parse_qs, urlparse

import httpx
import pytest
import respx

from app.config import settings
from app.core import COOKIE_NAME
from tests.conftest import PASSWORD, login, make_user


@pytest.fixture
async def other_client():
    from app.main import app

    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as c:
        yield c


@pytest.fixture
def email_on(monkeypatch):
    monkeypatch.setattr(settings, "RESEND_API_KEY", "re_test")
    with respx.mock(assert_all_called=False) as mock:
        route = mock.post("https://api.resend.com/emails").respond(200, json={"id": "e1"})
        yield route


@pytest.fixture
def google_on(monkeypatch):
    monkeypatch.setattr(settings, "GOOGLE_CLIENT_ID", "cid.apps.googleusercontent.com")
    monkeypatch.setattr(settings, "GOOGLE_CLIENT_SECRET", "secret")
    monkeypatch.setattr(settings, "APP_URL", "https://pravas.test")


def _reset_link(route) -> str:
    text = json.loads(route.calls.last.request.content)["text"]
    return next(w for w in text.split() if "/reset-password?token=" in w)


async def test_options_reflect_configuration(client, monkeypatch):
    assert (await client.get("/api/auth/options")).json() == {
        "google": False,
        "password_reset": False,
        "demo": False,
        "calls": False,
    }
    monkeypatch.setattr(settings, "DEMO_MODE", True)
    assert (await client.get("/api/auth/options")).json()["demo"] is True


# ── Password reset ──────────────────────────────────────────────────────
async def test_password_reset_flow(db, client, other_client, email_on):
    user = await make_user(db, "student", "riya@example.com")
    await login(other_client, user["email"])  # a session that the reset must end

    unknown = await client.post("/api/auth/password/forgot", json={"email": "nobody@example.com"})
    assert unknown.status_code == 202 and unknown.json() == {"sent": True} and not email_on.called

    r = await client.post("/api/auth/password/forgot", json={"email": "Riya@Example.com"})
    assert r.status_code == 202 and r.json() == {"sent": True} and email_on.call_count == 1
    link = _reset_link(email_on)
    assert link.startswith(f"{settings.app_url}/reset-password?token=")
    token = parse_qs(urlparse(link).query)["token"][0]
    assert await db.password_resets.count_documents({"token_hash": token}) == 0  # only the hash is stored

    done = await client.post("/api/auth/password/reset", json={"token": token, "password": "brand-new-pass"})
    assert done.status_code == 200 and done.json()["user"]["email"] == "riya@example.com"
    assert (await client.get("/api/auth/me")).status_code == 200  # signed straight in
    assert (await other_client.get("/api/auth/me")).status_code == 401  # older session ended

    again = await client.post("/api/auth/password/reset", json={"token": token, "password": "another-pass-1"})
    assert again.status_code == 400 and again.json()["error"]["code"] == "invalid_token"
    ok = await other_client.post("/api/auth/login", json={"email": "riya@example.com", "password": "brand-new-pass"})
    assert ok.status_code == 200


async def test_password_reset_unavailable_without_email_provider(client):
    r = await client.post("/api/auth/password/forgot", json={"email": "a@example.com"})
    assert r.status_code == 503 and r.json()["error"]["code"] == "email_unavailable"


async def test_change_password_ends_other_sessions(db, client, other_client):
    user = await make_user(db, "student", "dev@example.com")
    await login(client, user["email"])
    await login(other_client, user["email"])
    bad = await client.post("/api/auth/password/change", json={"current_password": "nope", "new_password": "x" * 10})
    assert bad.status_code == 400 and bad.json()["error"]["fields"]["current_password"]
    r = await client.post("/api/auth/password/change", json={"current_password": PASSWORD, "new_password": "x" * 10})
    assert r.status_code == 200
    assert (await client.get("/api/auth/me")).status_code == 200
    assert (await other_client.get("/api/auth/me")).status_code == 401


# ── Account deletion ────────────────────────────────────────────────────
async def test_delete_account_removes_personal_data(db, client, student):
    lead = (await db.leads.insert_one({"user_id": student["_id"], "name": "Aarav", "notes": []})).inserted_id
    conv = (await db.conversations.insert_one({"lead_id": lead, "turns": []})).inserted_id
    await db.kb_gaps.insert_one({"question": "q", "conversation_id": conv})
    await db.appointments.insert_one({"student_id": student["_id"], "status": "booked"})

    wrong = await client.post("/api/auth/delete-account", json={"password": "wrong"})
    assert wrong.status_code == 400
    r = await client.post("/api/auth/delete-account", json={"password": PASSWORD})
    assert r.status_code == 204
    assert await db.users.count_documents({"_id": student["_id"]}) == 0
    assert await db.leads.count_documents({}) == 0 and await db.conversations.count_documents({}) == 0
    assert await db.appointments.count_documents({}) == 0
    assert "conversation_id" not in await db.kb_gaps.find_one({})  # the anonymous question stays for the KB
    assert (await client.get("/api/auth/me")).status_code == 401


async def test_staff_cannot_delete_their_own_account(staff_client):
    r = await staff_client.post("/api/auth/delete-account", json={"password": PASSWORD})
    assert r.status_code == 403


# ── Demo sign-in ────────────────────────────────────────────────────────
async def test_demo_sign_in(db, client, monkeypatch):
    assert (await client.post("/api/auth/demo", json={"role": "student"})).status_code == 404
    monkeypatch.setattr(settings, "DEMO_MODE", True)
    assert (await client.post("/api/auth/demo", json={"role": "counsellor"})).status_code == 503  # not seeded
    await make_user(db, "counsellor", "arjun@pravas.example")
    r = await client.post("/api/auth/demo", json={"role": "counsellor"})
    assert r.status_code == 200 and r.json()["user"]["role"] == "counsellor"
    assert (await client.post("/api/auth/demo", json={"role": "admin"})).status_code == 422
    shared = await client.post(
        "/api/auth/password/change", json={"current_password": PASSWORD, "new_password": "x" * 9}
    )
    assert shared.status_code == 403 and shared.json()["error"]["code"] == "demo_account"


# ── Google sign-in ──────────────────────────────────────────────────────
async def _google_round_trip(client, profile: dict, next_path: str | None = None) -> httpx.Response:
    start = await client.get("/api/auth/google/start", params={"next": next_path} if next_path else None)
    assert start.status_code == 303
    params = parse_qs(urlparse(start.headers["location"]).query)
    assert params["code_challenge_method"] == ["S256"] and params["redirect_uri"] == [
        "https://pravas.test/api/auth/google/callback"
    ]
    with respx.mock() as mock:
        token = mock.post("https://oauth2.googleapis.com/token").respond(200, json={"access_token": "at"})
        mock.get("https://openidconnect.googleapis.com/v1/userinfo").respond(200, json=profile)
        r = await client.get("/api/auth/google/callback", params={"code": "c0de", "state": params["state"][0]})
    sent = parse_qs(token.calls.last.request.content.decode())
    assert sent["code_verifier"][0] and sent["code"] == ["c0de"]  # PKCE verifier travels with the code
    return r


async def test_google_sign_in_creates_and_reuses_account(db, client, google_on):
    profile = {"sub": "g-1", "email": "Neha@Gmail.com", "email_verified": True, "name": "Neha Rao"}
    r = await _google_round_trip(client, profile, next_path="/app/chat")
    assert r.status_code == 303 and r.headers["location"] == "/app/chat"
    me = (await client.get("/api/auth/me")).json()["user"]
    assert me["email"] == "neha@gmail.com" and me["google_linked"] and not me["has_password"]

    await client.post("/api/auth/logout")
    again = await _google_round_trip(client, profile, next_path="//evil.example")
    assert again.headers["location"] == "/app"  # unsafe next ignored
    assert await db.users.count_documents({}) == 1


async def test_google_takes_over_an_unverified_password_signup(db, client, other_client, google_on):
    squatter = await make_user(db, "student", "victim@gmail.com")
    await login(other_client, squatter["email"])
    profile = {"sub": "g-2", "email": "victim@gmail.com", "email_verified": True, "name": "Victim"}
    assert (await _google_round_trip(client, profile)).headers["location"] == "/app"
    assert (await other_client.get("/api/auth/me")).status_code == 401  # squatter's session ended
    bad = await other_client.post("/api/auth/login", json={"email": "victim@gmail.com", "password": PASSWORD})
    assert bad.status_code == 401  # and the unproven password no longer works


async def test_google_rejects_bad_state_and_unverified_email(client, google_on):
    await client.get("/api/auth/google/start")
    forged = await client.get("/api/auth/google/callback", params={"code": "c", "state": "forged"})
    assert forged.headers["location"] == "/login?error=google_failed"
    r = await _google_round_trip(client, {"sub": "g-3", "email": "x@example.com", "email_verified": False})
    assert r.headers["location"] == "/login?error=google_unverified"
    cancelled = await client.get("/api/auth/google/callback", params={"error": "access_denied"})
    assert cancelled.headers["location"] == "/login?error=google_cancelled"


async def test_google_start_without_configuration(client):
    r = await client.get("/api/auth/google/start")
    assert r.status_code == 303 and r.headers["location"] == "/login?error=google_unavailable"


# ── Live ticket, crawlers ───────────────────────────────────────────────
async def test_live_ticket_is_not_a_session(staff_client, client):
    ticket = (await staff_client.get("/api/console/live/ticket")).json()["ticket"]
    client.cookies.set(COOKIE_NAME, ticket)
    assert (await client.get("/api/auth/me")).status_code == 401


async def test_robots_and_sitemap(client):
    robots = (await client.get("/robots.txt")).text
    assert "Disallow: /console" in robots and f"Sitemap: {settings.app_url}/sitemap.xml" in robots
    sitemap = await client.get("/sitemap.xml")
    assert sitemap.headers["content-type"].startswith("application/xml")
    assert f"<loc>{settings.app_url}/universities/" in sitemap.text and "/privacy</loc>" in sitemap.text
    assert "/login</loc>" not in sitemap.text  # noindex pages stay out


async def test_demo_counsellor_cannot_cause_real_side_effects(db, client, monkeypatch):
    monkeypatch.setattr(settings, "DEMO_MODE", True)
    await make_user(db, "counsellor", "arjun@pravas.example")
    await client.post("/api/auth/demo", json={"role": "counsellor"})
    demo_lead = (
        await db.leads.insert_one({"name": "Demo", "demo": True, "notes": [], "phone": "+919800000001"})
    ).inserted_id
    real_lead = (await db.leads.insert_one({"name": "Real", "notes": [], "phone": "+919800000002"})).inserted_id

    assert (await client.post(f"/api/console/leads/{demo_lead}/notes", json={"text": "hi"})).status_code == 201
    real = await client.post(f"/api/console/leads/{real_lead}/notes", json={"text": "hi"})
    assert real.status_code == 403 and real.json()["error"]["code"] == "demo_read_only"
    assert (await client.patch(f"/api/console/leads/{real_lead}", json={"status": "lost"})).status_code == 403
    sent = await client.post(f"/api/console/leads/{demo_lead}/messages", json={"body": "spam"})
    assert sent.status_code == 403
    kb = await client.post("/api/console/kb/entries", json={"title": "Fake fact", "text": "x" * 30, "tags": []})
    assert kb.status_code == 403


async def test_admin_demo_toggle_seeds_persists_and_turns_off(db, client, monkeypatch):
    monkeypatch.setattr(settings, "DEMO_MODE", False)
    monkeypatch.setattr(settings, "LLM_PROVIDERS", "anthropic")
    await make_user(db, "admin", "boss@pravas.example")
    await login(client, "boss@pravas.example")
    assert (await client.get("/api/auth/options")).json()["demo"] is False

    on = await client.put("/api/console/site/demo-mode", json={"enabled": True})
    assert on.status_code == 200 and settings.DEMO_MODE is True
    assert settings.LLM_PROVIDERS == "anthropic"  # seeding at runtime must not switch the live server's LLM off
    assert await db.users.find_one({"email": "arjun@pravas.example"})
    assert await db.leads.count_documents({"demo": True}) > 0
    assert (await db.site_settings.find_one({"_id": "site"}))["demo_mode"] is True

    settings.DEMO_MODE = False  # a restart reads the saved choice back
    from app.routes.console import load_site_settings  # noqa: PLC0415

    await load_site_settings(db)
    assert settings.DEMO_MODE is True

    from app.main import app  # noqa: PLC0415

    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as visitor:
        assert (await visitor.post("/api/auth/demo", json={"role": "counsellor"})).status_code == 200
        assert (await client.put("/api/console/site/demo-mode", json={"enabled": False})).status_code == 200
        assert (await visitor.get("/api/console/leads")).status_code == 401  # the shared session ended with the demo
        assert (await visitor.post("/api/auth/demo", json={"role": "student"})).status_code != 200


async def test_only_admins_toggle_demo_mode(db, client):
    await make_user(db, "counsellor", "c@pravas.example")
    await login(client, "c@pravas.example")
    assert (await client.put("/api/console/site/demo-mode", json={"enabled": True})).status_code == 403


async def test_session_check_is_200_whether_or_not_signed_in(db, client):
    assert (await client.get("/api/auth/session")).json() == {"user": None}
    await make_user(db, "student", "s@pravas.example")
    await login(client, "s@pravas.example")
    assert (await client.get("/api/auth/session")).json()["user"]["email"] == "s@pravas.example"
