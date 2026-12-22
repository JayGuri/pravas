"""Authentication: email + password or Google accounts in an httpOnly session cookie, password reset
by email, account deletion, demo sign-in, and phone verification that links phone-call leads to the
student's account."""

from __future__ import annotations

import base64
import hashlib
import hmac
import secrets
from datetime import timedelta
from typing import Literal
from urllib.parse import urlencode

from fastapi import APIRouter, Depends, Request, Response
from fastapi.responses import RedirectResponse
from loguru import logger
from pydantic import BaseModel, EmailStr, Field
from pymongo.errors import DuplicateKeyError

from app import integrations
from app.ai.scoring import ALL_FIELDS
from app.config import settings
from app.core import (
    COOKIE_NAME,
    DEMO_ACCOUNTS,
    ApiError,
    clear_session_cookie,
    client_key,
    create_purpose_token,
    current_user,
    decode_purpose_token,
    hash_password,
    is_demo_account,
    login_limiter,
    normalize_phone,
    now,
    phone_limiter,
    public_user,
    set_session_cookie,
    user_from_token,
    verify_password,
)
from app.db import get_db

router = APIRouter(prefix="/auth", tags=["auth"])


class SignupIn(BaseModel):
    name: str = Field(min_length=2, max_length=80)
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)
    phone: str | None = Field(None, max_length=20)  # kept as pending_phone until verified by SMS


class LoginIn(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=128)


class PhoneStartIn(BaseModel):
    phone: str = Field(min_length=8, max_length=20)


class PhoneVerifyIn(PhoneStartIn):
    code: str = Field(pattern=r"^\d{4,8}$")


@router.post("/signup", status_code=201)
async def signup(body: SignupIn, response: Response, request: Request):
    login_limiter.check(f"signup:{client_key(request)}")
    phone = _phone_or_422(body.phone) if body.phone and body.phone.strip() else None
    user = {
        "name": body.name.strip(),
        "email": body.email.lower(),
        "password_hash": hash_password(body.password),
        "role": "student",
        "phone": None,
        "pending_phone": phone,  # only a verified number is trusted (it links phone-call history)
        "phone_verified": False,
        "created_at": now(),
    }
    try:
        user["_id"] = (await get_db().users.insert_one(user)).inserted_id
    except DuplicateKeyError as e:
        raise ApiError(
            409,
            "email_taken",
            "An account with this email already exists. Try signing in.",
            {"email": "Already registered"},
        ) from e
    set_session_cookie(response, user)
    return {"user": public_user(user)}


@router.post("/login")
async def login(body: LoginIn, response: Response, request: Request):
    login_limiter.check(f"login:{client_key(request)}:{body.email.lower()}")
    user = await get_db().users.find_one({"email": body.email.lower()})
    if not user or not verify_password(body.password, user.get("password_hash", "")) or user.get("active") is False:
        raise ApiError(401, "invalid_credentials", "That email and password don't match.")
    set_session_cookie(response, user)
    return {"user": public_user(user)}


@router.post("/logout", status_code=204)
async def logout(response: Response):
    clear_session_cookie(response)
    response.status_code = 204
    return response


@router.get("/me")
async def me(user: dict = Depends(current_user)):
    return {"user": public_user(user)}


@router.get("/session")
async def session(request: Request):
    """Who is signed in, if anyone. 200 either way, so a signed-out page load doesn't log a failed request."""
    user = await user_from_token(request.cookies.get(COOKIE_NAME))
    return {"user": public_user(user) if user else None}


@router.get("/options")
async def options():
    """Which sign-in features this server offers, so the UI never shows a button that can't work."""
    return {
        "google": settings.google_configured,
        "password_reset": integrations.email_configured() or settings.is_dev,
        "demo": settings.DEMO_MODE,
        "calls": settings.twilio_configured,
    }


# ── Google sign-in ──────────────────────────────────────────────────────
OAUTH_COOKIE = "pravas_oauth"
OAUTH_PATH = "/api/auth/google"


def _safe_next(raw: str | None) -> str | None:
    """Only same-site paths, so the callback can't be turned into an open redirect."""
    if raw and raw.startswith("/") and not raw.startswith("//") and "\\" not in raw and len(raw) < 300:
        return raw
    return None


def _redirect_uri() -> str:
    return f"{settings.app_url}{OAUTH_PATH}/callback"


@router.get("/google/start", include_in_schema=False)
async def google_start(next: str | None = None):
    if not settings.google_configured:
        return RedirectResponse("/login?error=google_unavailable", 303)
    state, verifier = secrets.token_urlsafe(24), secrets.token_urlsafe(48)
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
    params = {
        "client_id": settings.GOOGLE_CLIENT_ID,
        "redirect_uri": _redirect_uri(),
        "response_type": "code",
        "scope": "openid email profile",
        "state": state,
        "code_challenge": challenge,
        "code_challenge_method": "S256",
        "prompt": "select_account",
    }
    response = RedirectResponse(f"{integrations.GOOGLE_AUTH_URL}?{urlencode(params)}", 303)
    flow = create_purpose_token("oauth", 600, state=state, verifier=verifier, next=_safe_next(next))
    response.set_cookie(
        OAUTH_COOKIE, flow, max_age=600, httponly=True, secure=settings.cookie_secure, samesite="lax", path=OAUTH_PATH
    )
    return response


@router.get("/google/callback", include_in_schema=False)
async def google_callback(
    request: Request, code: str | None = None, state: str | None = None, error: str | None = None
):
    def done(location: str) -> RedirectResponse:
        r = RedirectResponse(location, 303)
        r.delete_cookie(OAUTH_COOKIE, path=OAUTH_PATH)
        return r

    flow = decode_purpose_token(request.cookies.get(OAUTH_COOKIE), "oauth")
    if error:
        return done("/login?error=google_cancelled")
    if not settings.google_configured or not flow or not code or not state:
        return done("/login?error=google_failed")
    if not hmac.compare_digest(state, flow.get("state", "")):
        return done("/login?error=google_failed")
    try:
        profile = await integrations.google_profile(code, flow["verifier"], _redirect_uri())
    except Exception as e:  # network, bad code, Google outage: the user just retries
        logger.warning("Google sign-in failed: {}", e)
        return done("/login?error=google_failed")
    if not profile.get("email_verified"):
        return done("/login?error=google_unverified")
    user = await _user_for_google(profile)
    if user is None:
        return done("/login?error=account_disabled")
    home = "/app" if user["role"] == "student" else "/console"
    nxt = flow.get("next")
    allowed = nxt and nxt.startswith(home)
    response = done(nxt if allowed else home)
    set_session_cookie(response, user)
    return response


async def _user_for_google(profile: dict) -> dict | None:
    db = get_db()
    sub, email = str(profile["sub"]), profile["email"].lower()
    user = await db.users.find_one({"google_sub": sub})
    if user is None:
        user = await db.users.find_one({"email": email})
        if user is not None:
            update: dict = {"$set": {"google_sub": sub, "email_verified": True}}
            if user["role"] == "student" and not user.get("email_verified") and user.get("password_hash"):
                # Anyone could have signed up with this address before its owner arrived. Google has
                # proved who owns it, so the unproven password stops working (they can reset it).
                update["$unset"] = {"password_hash": ""}
                update["$inc"] = {"session_version": 1}
            await db.users.update_one({"_id": user["_id"]}, update)
            user = await db.users.find_one({"_id": user["_id"]})
        else:
            doc = {
                "name": (profile.get("name") or email.split("@")[0])[:80],
                "email": email,
                "role": "student",
                "google_sub": sub,
                "email_verified": True,
                "phone": None,
                "pending_phone": None,
                "phone_verified": False,
                "created_at": now(),
            }
            try:
                doc["_id"] = (await db.users.insert_one(doc)).inserted_id
                user = doc
            except DuplicateKeyError:  # a parallel callback for the same person won the race
                user = await db.users.find_one({"email": email})
    if user is None or user.get("active") is False:
        return None
    return user


# ── Password reset and change ───────────────────────────────────────────
RESET_MINUTES = 30


class ForgotIn(BaseModel):
    email: EmailStr


class ResetIn(BaseModel):
    token: str = Field(min_length=20, max_length=200)
    password: str = Field(min_length=8, max_length=128)


class ChangePasswordIn(BaseModel):
    current_password: str | None = Field(None, max_length=128)
    new_password: str = Field(min_length=8, max_length=128)


def _token_hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


@router.post("/password/forgot", status_code=202)
async def forgot_password(body: ForgotIn, request: Request):
    if not integrations.email_configured() and not settings.is_dev:
        raise ApiError(503, "email_unavailable", "Password reset by email isn't set up on this server yet.")
    login_limiter.check(f"forgot:{client_key(request)}")
    out: dict = {"sent": True}  # same answer whether or not the account exists
    db = get_db()
    user = await db.users.find_one({"email": body.email.lower(), "active": {"$ne": False}})
    if user:
        token = secrets.token_urlsafe(32)
        await db.password_resets.delete_many({"user_id": user["_id"]})
        await db.password_resets.insert_one(
            {
                "user_id": user["_id"],
                "token_hash": _token_hash(token),
                "expires_at": now() + timedelta(minutes=RESET_MINUTES),
                "created_at": now(),
            }
        )
        link = f"{settings.app_url}/reset-password?token={token}"
        if integrations.email_configured():
            await integrations.send_email(
                user["email"],
                "Reset your Pravas password",
                f"Hi {user.get('name', '').split(' ')[0] or 'there'},\n\n"
                f"Use this link to choose a new password. It works once and expires in {RESET_MINUTES} minutes:\n\n"
                f"{link}\n\nIf you didn't ask for this, you can ignore this email; your password hasn't changed.\n",
            )
        else:
            out["dev_link"] = link  # development only: no email provider configured
    return out


@router.post("/password/reset")
async def reset_password(body: ResetIn, response: Response):
    db = get_db()
    record = await db.password_resets.find_one_and_delete(
        {"token_hash": _token_hash(body.token), "expires_at": {"$gt": now()}}
    )
    user = await db.users.find_one({"_id": record["user_id"]}) if record else None
    if not user or user.get("active") is False:
        raise ApiError(400, "invalid_token", "This reset link is invalid or has expired. Request a new one.")
    await db.users.update_one(
        {"_id": user["_id"]},
        {
            "$set": {"password_hash": hash_password(body.password), "email_verified": True},
            "$inc": {"session_version": 1},
        },
    )
    user = await db.users.find_one({"_id": user["_id"]})
    set_session_cookie(response, user)  # the link proved who they are, so sign them straight in
    return {"user": public_user(user)}


@router.post("/password/change")
async def change_password(body: ChangePasswordIn, response: Response, user: dict = Depends(current_user)):
    _refuse_demo_account(user)
    login_limiter.check(f"change:{user['_id']}")
    if user.get("password_hash") and not verify_password(body.current_password or "", user["password_hash"]):
        raise ApiError(
            400, "wrong_password", "Your current password is incorrect.", {"current_password": "Incorrect password"}
        )
    db = get_db()
    await db.users.update_one(
        {"_id": user["_id"]},
        {"$set": {"password_hash": hash_password(body.new_password)}, "$inc": {"session_version": 1}},
    )
    user = await db.users.find_one({"_id": user["_id"]})
    set_session_cookie(response, user)  # this session continues; every other one ends
    return {"user": public_user(user)}


# ── Account deletion ────────────────────────────────────────────────────
class DeleteAccountIn(BaseModel):
    password: str | None = Field(None, max_length=128)


@router.post("/delete-account", status_code=204)
async def delete_account(body: DeleteAccountIn, response: Response, user: dict = Depends(current_user)):
    if user["role"] != "student":
        raise ApiError(403, "staff_account", "Staff accounts are removed by an admin from the Team page.")
    _refuse_demo_account(user)
    if user.get("password_hash") and not verify_password(body.password or "", user["password_hash"]):
        raise ApiError(400, "wrong_password", "That password is incorrect.", {"password": "Incorrect password"})
    db = get_db()
    lead = await db.leads.find_one({"user_id": user["_id"]})
    if lead:
        conv_ids = [c["_id"] async for c in db.conversations.find({"lead_id": lead["_id"]}, {"_id": 1})]
        await db.kb_gaps.update_many({"conversation_id": {"$in": conv_ids}}, {"$unset": {"conversation_id": ""}})
        await db.conversations.delete_many({"lead_id": lead["_id"]})
        await db.outbound_messages.delete_many({"lead_id": lead["_id"]})
        await db.leads.delete_one({"_id": lead["_id"]})
    await db.appointments.delete_many({"student_id": user["_id"]})
    await db.password_resets.delete_many({"user_id": user["_id"]})
    await db.users.delete_one({"_id": user["_id"]})
    logger.info("Account deleted at the user's request: {}", user["_id"])
    clear_session_cookie(response)
    response.status_code = 204
    return response


# ── Demo sign-in ────────────────────────────────────────────────────────


class DemoIn(BaseModel):
    role: Literal["student", "counsellor"]


@router.post("/demo")
async def demo_sign_in(body: DemoIn, response: Response, request: Request):
    if not settings.DEMO_MODE:
        raise ApiError(404, "not_found", "Demo sign-in is not enabled on this server.")
    login_limiter.check(f"demo:{client_key(request)}")
    user = await get_db().users.find_one({"email": DEMO_ACCOUNTS[body.role], "active": {"$ne": False}})
    if not user:
        raise ApiError(503, "demo_unavailable", "The demo accounts haven't been created yet. Try again shortly.")
    set_session_cookie(response, user)
    return {"user": public_user(user)}


def _refuse_demo_account(user: dict) -> None:
    if is_demo_account(user):
        raise ApiError(403, "demo_account", "Demo accounts are shared, so their password can't be changed or deleted.")


def _phone_or_422(raw: str) -> str:
    phone = normalize_phone(raw)
    if not phone:
        raise ApiError(
            422,
            "invalid_phone",
            "Enter a valid mobile number, e.g. +91 98765 43210.",
            {"phone": "Invalid phone number"},
        )
    return phone


@router.post("/phone/start")
async def phone_start(body: PhoneStartIn, user: dict = Depends(current_user)):
    phone = _phone_or_422(body.phone)
    phone_limiter.check(f"phone:{user['_id']}")
    taken = await get_db().users.find_one({"phone": phone, "phone_verified": True, "_id": {"$ne": user["_id"]}})
    if taken:
        raise ApiError(409, "phone_taken", "That number is already verified on another account.")
    return await integrations.start_phone_verification(phone)


@router.post("/phone/verify")
async def phone_verify(body: PhoneVerifyIn, user: dict = Depends(current_user)):
    phone = _phone_or_422(body.phone)
    if not await integrations.check_phone_verification(phone, body.code):
        raise ApiError(400, "invalid_code", "That code is incorrect or has expired.", {"code": "Incorrect code"})
    db = get_db()
    try:
        await db.users.update_one(
            {"_id": user["_id"]}, {"$set": {"phone": phone, "phone_verified": True}, "$unset": {"pending_phone": ""}}
        )
    except DuplicateKeyError as e:
        raise ApiError(409, "phone_taken", "That number is already verified on another account.") from e
    await link_phone_lead(db, user, phone)
    user.update(phone=phone, phone_verified=True)
    return {"user": public_user(user)}


async def link_phone_lead(db, user: dict, phone: str) -> None:
    """Attach the student's phone-call history to their account (merging into an existing web lead)."""
    phone_lead = await db.leads.find_one({"phone": phone, "user_id": None})
    own = await db.leads.find_one({"user_id": user["_id"]})
    if phone_lead is None:
        if own:
            await db.leads.update_one({"_id": own["_id"]}, {"$set": {"phone": phone}})
        return
    if own is None:
        await db.leads.update_one(
            {"_id": phone_lead["_id"]}, {"$set": {"user_id": user["_id"], "email": user["email"]}}
        )
        return
    fill = {
        f: phone_lead[f] for f in ALL_FIELDS if own.get(f) in (None, "", []) and phone_lead.get(f) not in (None, "", [])
    }
    meta = {
        f"field_meta.{f}": phone_lead.get("field_meta", {}).get(f)
        for f in fill
        if phone_lead.get("field_meta", {}).get(f)
    }
    await db.leads.update_one(
        {"_id": own["_id"]},
        {"$set": {**fill, **meta, "phone": phone}, "$push": {"notes": {"$each": phone_lead.get("notes", [])}}},
    )
    await db.conversations.update_many({"lead_id": phone_lead["_id"]}, {"$set": {"lead_id": own["_id"]}})
    await db.outbound_messages.update_many({"lead_id": phone_lead["_id"]}, {"$set": {"lead_id": own["_id"]}})
    await db.leads.delete_one({"_id": phone_lead["_id"]})
