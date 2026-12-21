"""MongoDB access (PyMongo native async client) and idempotent index management.

Index creation is additive only: startup never drops or rewrites data.
"""

from __future__ import annotations

from urllib.parse import urlparse

from pymongo import ASCENDING, DESCENDING, AsyncMongoClient
from pymongo.asynchronous.database import AsyncDatabase

from app.config import settings

_client: AsyncMongoClient | None = None
_db: AsyncDatabase | None = None


def _db_name(uri: str) -> str:
    return urlparse(uri).path.strip("/") or "pravas"


async def connect(uri: str | None = None) -> AsyncDatabase:
    global _client, _db
    if _db is not None:
        return _db
    uri = uri or settings.MONGODB_URI
    _client = AsyncMongoClient(uri, serverSelectionTimeoutMS=5000, tz_aware=True)
    _db = _client[_db_name(uri)]
    await _db.command("ping")
    await ensure_indexes(_db)
    return _db


async def disconnect() -> None:
    global _client, _db
    if _client is not None:
        await _client.close()
    _client, _db = None, None


def get_db() -> AsyncDatabase:
    if _db is None:
        raise RuntimeError("Database not connected")
    return _db


async def ping() -> bool:
    try:
        return (await get_db().command("ping")).get("ok") == 1
    except Exception:
        return False


async def ensure_indexes(db: AsyncDatabase) -> None:
    await db.users.create_index("email", unique=True)
    await db.users.create_index(
        "phone", unique=True, partialFilterExpression={"phone_verified": True, "phone": {"$type": "string"}}
    )

    await db.users.create_index("google_sub", unique=True, partialFilterExpression={"google_sub": {"$type": "string"}})
    await db.password_resets.create_index("token_hash", unique=True)
    await db.password_resets.create_index("expires_at", expireAfterSeconds=0)  # Mongo drops expired links
    await db.leads.create_index("phone", unique=True, partialFilterExpression={"phone": {"$type": "string"}})
    await db.leads.create_index("user_id", unique=True, partialFilterExpression={"user_id": {"$type": "objectId"}})
    await db.leads.create_index([("score.total", DESCENDING)])
    await db.leads.create_index("score.classification")
    await db.leads.create_index("status")
    await db.leads.create_index([("last_contact_at", DESCENDING)])
    await db.leads.create_index("assigned_to")

    await db.conversations.create_index([("lead_id", ASCENDING), ("started_at", DESCENDING)])
    await db.conversations.create_index(
        "external_id", unique=True, partialFilterExpression={"external_id": {"$type": "string"}}
    )
    await db.conversations.create_index([("status", ASCENDING), ("started_at", DESCENDING)])

    # A counsellor can never hold two booked appointments at the same start time.
    await db.appointments.create_index(
        [("counsellor_id", ASCENDING), ("starts_at", ASCENDING)],
        unique=True,
        partialFilterExpression={"status": "booked"},
        name="no_double_booking",
    )
    await db.appointments.create_index([("student_id", ASCENDING), ("starts_at", ASCENDING)])
    await db.appointments.create_index("starts_at")

    await db.kb_gaps.create_index(
        "normalized", unique=True, partialFilterExpression={"status": "open"}, name="one_open_gap_per_question"
    )
    await db.kb_gaps.create_index([("status", ASCENDING), ("last_seen_at", DESCENDING)])

    await db.outbound_messages.create_index([("created_at", DESCENDING)])
    await db.outbound_messages.create_index("lead_id")
