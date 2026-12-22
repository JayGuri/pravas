"""Cross-cutting concerns: errors, time/ids, auth (bcrypt + JWT cookie), rate limiting, logging."""

from __future__ import annotations

import math
import re
import sys
import time
from collections import defaultdict, deque
from datetime import UTC, datetime, timedelta
from typing import Any

import bcrypt
import jwt
from bson import ObjectId
from bson.errors import InvalidId
from fastapi import Depends, Request
from fastapi.responses import JSONResponse
from loguru import logger

from app.config import settings
from app.db import get_db

COOKIE_NAME = "pravas_session"
ROLES = ("student", "counsellor", "admin")


# ── Errors ──────────────────────────────────────────────────────────────
class ApiError(Exception):
    """Raised anywhere; rendered as {"error": {"code", "message", "fields"?}}."""

    def __init__(
        self,
        status: int,
        code: str,
        message: str,
        fields: dict[str, str] | None = None,
        headers: dict[str, str] | None = None,
    ):
        super().__init__(message)
        self.status, self.code, self.message, self.fields = status, code, message, fields
        self.headers = headers


def error_body(code: str, message: str, fields: dict[str, str] | None = None) -> dict:
    body: dict[str, Any] = {"code": code, "message": message}
    if fields:
        body["fields"] = fields
    return {"error": body}


def not_found(what: str = "Resource") -> ApiError:
    return ApiError(404, "not_found", f"{what} not found")


async def api_error_handler(_: Request, exc: ApiError) -> JSONResponse:
    return JSONResponse(
        status_code=exc.status, content=error_body(exc.code, exc.message, exc.fields), headers=exc.headers
    )


# ── Time / ids / formatting ─────────────────────────────────────────────
def now() -> datetime:
    return datetime.now(UTC)


def oid(value: str | ObjectId, what: str = "Resource") -> ObjectId:
    if isinstance(value, ObjectId):
        return value
    try:
        return ObjectId(value)
    except (InvalidId, TypeError):
        raise not_found(what) from None


def iso(value: datetime | None) -> str | None:
    if value is None:
        return None
    if value.tzinfo is None:
        value = value.replace(tzinfo=UTC)
    return value.astimezone(UTC).isoformat().replace("+00:00", "Z")


def normalize_phone(raw: str | None) -> str | None:
    """Return E.164 (+<digits>) or None. Bare 10-digit numbers are treated as Indian (+91)."""
    if not raw:
        return None
    digits = re.sub(r"[^\d+]", "", raw.replace("whatsapp:", ""))
    if digits.startswith("+"):
        rest = digits[1:]
        return f"+{rest}" if 8 <= len(rest) <= 15 and rest.isdigit() else None
    if len(digits) == 10 and digits[0] in "6789":
        return f"+91{digits}"
    if len(digits) == 12 and digits.startswith("91"):
        return f"+{digits}"
    return None


def escape_regex(text: str) -> str:
    return re.escape(text.strip())[:100]


# ── Passwords / tokens ──────────────────────────────────────────────────
def hash_password(password: str) -> str:
    return bcrypt.hashpw(password.encode()[:72], bcrypt.gensalt(rounds=12)).decode()


def verify_password(password: str, hashed: str) -> bool:
    try:
        return bcrypt.checkpw(password.encode()[:72], hashed.encode())
    except ValueError:
        return False


def create_session_token(user_id: str, role: str, version: int = 0) -> str:
    payload = {
        "sub": user_id,
        "role": role,
        "sv": version,  # bumped on password change/reset, which ends every older session
        "iat": now(),
        "exp": now() + timedelta(days=settings.SESSION_DAYS),
    }
    return jwt.encode(payload, settings.JWT_SECRET, algorithm="HS256")


def create_purpose_token(purpose: str, seconds: int, **claims) -> str:
    """Short-lived signed token for one job (WebSocket ticket, OAuth state). Never accepted as a session."""
    payload = {**claims, "purpose": purpose, "exp": now() + timedelta(seconds=seconds)}
    return jwt.encode(payload, settings.JWT_SECRET, algorithm="HS256")


def decode_purpose_token(token: str | None, purpose: str) -> dict | None:
    claims = _decode(token) if token else None
    return claims if claims and claims.get("purpose") == purpose else None


def _decode(token: str) -> dict | None:
    try:
        return jwt.decode(token, settings.JWT_SECRET, algorithms=["HS256"])
    except jwt.PyJWTError:
        return None


def decode_session_token(token: str) -> dict | None:
    claims = _decode(token)
    return claims if claims and "purpose" not in claims else None


def set_session_cookie(response, user: dict) -> None:
    response.set_cookie(
        COOKIE_NAME,
        create_session_token(str(user["_id"]), user["role"], user.get("session_version", 0)),
        max_age=settings.SESSION_DAYS * 86400,
        httponly=True,
        secure=settings.cookie_secure,
        samesite="lax",
        path="/",
    )


def clear_session_cookie(response) -> None:
    response.delete_cookie(COOKIE_NAME, path="/")


def public_user(doc: dict) -> dict:
    return {
        "id": str(doc["_id"]),
        "name": doc.get("name"),
        "email": doc.get("email"),
        "role": doc.get("role", "student"),
        "phone": doc.get("phone"),
        "phone_verified": bool(doc.get("phone_verified")),
        "pending_phone": doc.get("pending_phone"),
        "has_password": bool(doc.get("password_hash")),
        "google_linked": bool(doc.get("google_sub")),
        "created_at": iso(doc.get("created_at")),
    }


async def user_from_token(token: str | None) -> dict | None:
    claims = decode_session_token(token) if token else None
    return await _user_for_claims(claims, check_version=True)


async def _user_for_claims(claims: dict | None, check_version: bool) -> dict | None:
    if not claims:
        return None
    try:
        user = await get_db().users.find_one({"_id": ObjectId(claims["sub"])})
    except (InvalidId, KeyError, TypeError):
        return None
    if not user or user.get("active") is False:
        return None  # deactivation ends existing sessions immediately
    if check_version and claims.get("sv", 0) != user.get("session_version", 0):
        return None  # signed out by a password change
    return user


async def user_from_ticket(ticket: str | None) -> dict | None:
    """The user behind a live-feed ticket (lets the WebSocket authenticate across origins)."""
    return await _user_for_claims(decode_purpose_token(ticket, "live"), check_version=False)


async def current_user(request: Request) -> dict:
    user = await user_from_token(request.cookies.get(COOKIE_NAME))
    if not user:
        raise ApiError(401, "unauthenticated", "Please sign in to continue")
    return user


def require_role(*roles: str):
    async def dependency(user: dict = Depends(current_user)) -> dict:
        if user.get("role") not in roles:
            raise ApiError(403, "forbidden", "You do not have access to this area")
        return user

    return dependency


require_staff = require_role("counsellor", "admin")
require_admin = require_role("admin")
require_student = require_role("student")

# Shared one-click accounts in DEMO_MODE. Anyone on the internet can be them, so they may look around but
# not cause effects outside the demo: no messages to real phones, no knowledge-base edits that Priya would
# repeat to every student, and no changes to leads that aren't demo data.
DEMO_ACCOUNTS = {"student": "student@pravas.example", "counsellor": "arjun@pravas.example"}


def is_demo_account(user: dict) -> bool:
    return settings.DEMO_MODE and user.get("email") in DEMO_ACCOUNTS.values()


def demo_read_only(what: str) -> ApiError:
    return ApiError(403, "demo_read_only", f"The shared demo account can't {what}. Sign up or deploy your own copy.")


async def require_staff_writer(user: dict = Depends(require_staff)) -> dict:
    """Staff who may change shared state (messages, knowledge base); demo accounts may not."""
    if is_demo_account(user):
        raise demo_read_only("send messages or change the knowledge base")
    return user


# ── Rate limiting ───────────────────────────────────────────────────────
class RateLimiter:
    """Sliding-window limiter keyed by caller.

    ponytail: process-local; move to Redis if the API ever runs as more than one instance.
    """

    def __init__(self, limit: int, window_sec: float):
        self.limit, self.window = limit, window_sec
        self.hits: dict[str, deque[float]] = defaultdict(deque)

    def check(self, key: str) -> None:
        t = time.monotonic()
        q = self.hits[key]
        while q and t - q[0] > self.window:
            q.popleft()
        if len(q) >= self.limit:
            retry = max(1, math.ceil(self.window - (t - q[0])))
            raise ApiError(
                429,
                "rate_limited",
                "Too many requests. Please wait a moment and try again.",
                headers={"Retry-After": str(retry)},
            )
        q.append(t)

    def reset(self) -> None:
        self.hits.clear()


def client_key(request: Request) -> str:
    """The caller's IP for rate limiting. Entries left of the trusted hops are client-supplied, so ignore them."""
    hops = settings.TRUSTED_PROXY_HOPS
    if hops > 0:
        chain = [p.strip() for p in request.headers.get("x-forwarded-for", "").split(",") if p.strip()]
        if len(chain) >= hops:
            return chain[-hops]
    return request.client.host if request.client else "unknown"


login_limiter = RateLimiter(limit=10, window_sec=300)
chat_limiter = RateLimiter(limit=30, window_sec=60)
phone_limiter = RateLimiter(limit=5, window_sec=600)
guest_limiter = RateLimiter(limit=30, window_sec=600)  # visitors behind one Vercel edge share it
guest_daily_limiter = RateLimiter(limit=300, window_sec=86400)  # all visitors together: protects the LLM quota


# ── Logging ─────────────────────────────────────────────────────────────
def configure_logging() -> None:
    logger.remove()
    level = "INFO" if settings.is_production else "DEBUG"
    if settings.LOG_JSON:
        logger.add(sys.stderr, level=level, serialize=True)
    else:
        logger.add(
            sys.stderr, level=level, format="<green>{time:HH:mm:ss}</green> | <level>{level: <7}</level> | {message}"
        )
