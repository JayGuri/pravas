"""Authentication: email + password accounts in an httpOnly session cookie, plus phone verification
that links phone-call leads to the student's account."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Request, Response
from pydantic import BaseModel, EmailStr, Field
from pymongo.errors import DuplicateKeyError

from app import integrations
from app.ai.scoring import ALL_FIELDS
from app.core import (
    ApiError,
    clear_session_cookie,
    client_key,
    current_user,
    hash_password,
    login_limiter,
    normalize_phone,
    now,
    phone_limiter,
    public_user,
    set_session_cookie,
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
    set_session_cookie(response, str(user["_id"]), "student")
    return {"user": public_user(user)}


@router.post("/login")
async def login(body: LoginIn, response: Response, request: Request):
    login_limiter.check(f"login:{client_key(request)}:{body.email.lower()}")
    user = await get_db().users.find_one({"email": body.email.lower()})
    if not user or not verify_password(body.password, user.get("password_hash", "")) or user.get("active") is False:
        raise ApiError(401, "invalid_credentials", "That email and password don't match.")
    set_session_cookie(response, str(user["_id"]), user["role"])
    return {"user": public_user(user)}


@router.post("/logout", status_code=204)
async def logout(response: Response):
    clear_session_cookie(response)
    response.status_code = 204
    return response


@router.get("/me")
async def me(user: dict = Depends(current_user)):
    return {"user": public_user(user)}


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
