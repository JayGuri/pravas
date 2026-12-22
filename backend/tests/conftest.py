"""Test setup: a throwaway local MongoDB database (pravas_test), no LLM, no network.

Requires a MongoDB server (TEST_MONGODB_URI, default mongodb://127.0.0.1:27017/pravas_test).
The test database is dropped at the start of the session; it never touches the dev database.
"""

from __future__ import annotations

import os

os.environ.update(
    ENV="test",
    MONGODB_URI=os.environ.get("TEST_MONGODB_URI", "mongodb://127.0.0.1:27017/pravas_test"),
    LLM_PROVIDERS="",
    FX_ENABLED="false",
    TWILIO_ACCOUNT_SID="",
    TWILIO_AUTH_TOKEN="",
    TWILIO_WHATSAPP_FROM="",
    TWILIO_VERIFY_SERVICE_SID="",
    SARVAM_API_KEY="",
    DEMO_MODE="false",  # tests must not inherit a developer's backend/.env choices
    APP_URL="",
    GOOGLE_CLIENT_ID="",
    GOOGLE_CLIENT_SECRET="",
    RESEND_API_KEY="",
)

import httpx  # noqa: E402
import pytest  # noqa: E402
from pymongo import AsyncMongoClient  # noqa: E402

from app import db as database  # noqa: E402
from app.config import settings  # noqa: E402
from app.core import (  # noqa: E402
    chat_limiter,
    guest_daily_limiter,
    guest_limiter,
    hash_password,
    login_limiter,
    now,
    phone_limiter,
)

assert "test" in settings.MONGODB_URI, "refusing to run tests against a non-test database"

COLLECTIONS = (
    "users",
    "leads",
    "conversations",
    "appointments",
    "kb_gaps",
    "kb_entries",
    "outbound_messages",
    "live_metrics",
    "password_resets",
    "site_settings",
)
PASSWORD = "Sup3r-secret-pass"


@pytest.fixture(scope="session", autouse=True)
async def _database():
    client = AsyncMongoClient(settings.MONGODB_URI)
    await client.drop_database("pravas_test")
    await client.close()
    db = await database.connect()
    yield db
    await database.disconnect()


@pytest.fixture(autouse=True)
async def clean(_database):
    for name in COLLECTIONS:
        await _database[name].delete_many({})
    for limiter in (login_limiter, chat_limiter, phone_limiter, guest_limiter, guest_daily_limiter):
        limiter.reset()
    from app.ai import retrieval

    retrieval.set_custom_entries([])
    yield


@pytest.fixture
def db(_database):
    return _database


@pytest.fixture
async def client():
    from app.main import app

    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as c:
        yield c


async def make_user(db, role: str = "student", email: str | None = None, name: str | None = None, **extra) -> dict:
    email = email or f"{role}{await db.users.count_documents({})}@pravas.example"
    doc = {
        "name": name or f"Test {role.title()}",
        "email": email,
        "password_hash": hash_password(PASSWORD),
        "role": role,
        "phone": None,
        "phone_verified": False,
        "active": True,
        "created_at": now(),
        **extra,
    }
    doc["_id"] = (await db.users.insert_one(doc)).inserted_id
    return doc


async def login(client: httpx.AsyncClient, email: str) -> dict:
    r = await client.post("/api/auth/login", json={"email": email, "password": PASSWORD})
    assert r.status_code == 200, r.text
    return r.json()["user"]


@pytest.fixture
async def student(db, client):
    user = await make_user(db, "student", "student@pravas.example", "Aarav Mehta")
    await login(client, user["email"])
    return user


@pytest.fixture
async def counsellor(db):
    return await make_user(db, "counsellor", "arjun@pravas.example", "Arjun Desai")


@pytest.fixture
async def staff_client(db, counsellor):
    from app.main import app

    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as c:
        await login(c, counsellor["email"])
        yield c


@pytest.fixture
async def admin_client(db):
    from app.main import app

    admin = await make_user(db, "admin", "admin@pravas.example", "Meera Kapoor")
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as c:
        await login(c, admin["email"])
        yield c
