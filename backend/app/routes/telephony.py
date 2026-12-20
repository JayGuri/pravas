"""Twilio voice agent: language menu → Priya conversation over <Gather input="speech"> → brief on hang-up.

Webhooks must answer within Twilio's 15 s limit, so each turn runs under WEBHOOK_BUDGET_SEC; a turn
that overruns finishes in the background while the caller hears a short holding line.
"""

from __future__ import annotations

import asyncio
import re

from fastapi import APIRouter, Request
from fastapi.responses import Response
from loguru import logger
from twilio.request_validator import RequestValidator
from twilio.twiml.voice_response import Gather, VoiceResponse

from app import integrations
from app.ai import engine
from app.config import settings
from app.core import ApiError, normalize_phone, now
from app.db import get_db

router = APIRouter(tags=["telephony"])

LANG_BY_DIGIT = {"1": "en-IN", "2": "hi-IN", "3": "mr-IN"}
MENU = "Welcome to Fateh Education. For English, press 1. Hindi ke liye, 2 dabaiye. Marathi sathi, 3 daba."
REPROMPT = {
    "en-IN": "Sorry, I didn't catch that. Could you say it again?",
    "hi-IN": "Maaf kijiye, main sun nahi paayi. Kya aap phir se bol sakte hain?",
    "mr-IN": "Maaf kara, mala aiku aale nahi. Punha sangal ka?",
}
HOLDING = {
    "en-IN": "Give me a moment while I check that for you.",
    "hi-IN": "Ek pal dijiye, main check kar rahi hoon.",
    "mr-IN": "Ek kshan, mi tapasun sangte.",
}
GOODBYE = {
    "en-IN": "Thank you for calling Fateh Education. A counsellor will follow up with you soon. Goodbye!",
    "hi-IN": "Fateh Education ko call karne ke liye dhanyavaad. Hamare counsellor jald hi aapse sampark karenge.",
    "mr-IN": "Fateh Education la call kelyabaddal dhanyavaad. Aamche counsellor lavkarach samparka kartil.",
}
_BYE = re.compile(
    r"\b(bye|goodbye|that's all|thats all|nothing else|no thanks|bas itna|bas|rakhti|rakhta|thank you bye)\b", re.I
)


async def _validated_form(request: Request) -> dict:
    form = {k: str(v) for k, v in (await request.form()).items()}
    if not settings.TWILIO_VALIDATE_SIGNATURE:
        return form
    if not settings.twilio_configured:
        if settings.is_production:
            raise ApiError(503, "telephony_unavailable", "Telephony is not configured.")
        return form  # local development without Twilio credentials
    url = settings.public_url.rstrip("/") + request.url.path
    if request.url.query:
        url += "?" + request.url.query
    if not RequestValidator(settings.TWILIO_AUTH_TOKEN).validate(
        url, form, request.headers.get("X-Twilio-Signature", "")
    ):
        logger.warning("Rejected Twilio webhook with an invalid signature: {}", request.url.path)
        raise ApiError(403, "invalid_signature", "Invalid Twilio signature.")
    return form


def _twiml(vr: VoiceResponse) -> Response:
    return Response(str(vr), media_type="application/xml")


async def _speak(node, text: str, language: str) -> None:
    token = await integrations.synthesize(text, language)
    if token:
        node.play(f"{settings.public_url.rstrip('/')}/tts/{token}")
    else:
        node.say(text, voice=integrations.TWILIO_VOICES.get(language), language=language)


async def _listen(vr: VoiceResponse, text: str, language: str) -> None:
    gather = Gather(
        input="speech",
        action="/webhooks/twilio/turn",
        method="POST",
        language=language,
        speech_timeout="auto",
        timeout=6,
        action_on_empty_result=True,
    )
    await _speak(gather, text, language)
    vr.append(gather)


@router.post("/webhooks/twilio/voice")
async def incoming_call(request: Request):
    await _validated_form(request)
    vr = VoiceResponse()
    gather = Gather(num_digits=1, action="/webhooks/twilio/language", method="POST", timeout=6)
    gather.say(MENU, voice=integrations.TWILIO_VOICES["en-IN"], language="en-IN")
    vr.append(gather)
    vr.redirect("/webhooks/twilio/language?Digits=1", method="POST")  # no key press: continue in English
    return _twiml(vr)


@router.post("/webhooks/twilio/language")
async def choose_language(request: Request):
    form = await _validated_form(request)
    digits = form.get("Digits") or request.query_params.get("Digits") or "1"
    language = LANG_BY_DIGIT.get(digits, "en-IN")
    phone = normalize_phone(form.get("From")) or form.get("From") or "unknown"
    call_sid = form.get("CallSid") or ""
    db = get_db()
    conv = await db.conversations.find_one({"external_id": call_sid}) if call_sid else None
    if conv is None:
        lead = await engine.get_or_create_lead_for_phone(db, phone)
        conv = await engine.start_conversation(db, lead, "phone", language, external_id=call_sid or None)
    vr = VoiceResponse()
    await _listen(vr, conv["turns"][0]["text"], conv["language"])
    return _twiml(vr)


@router.post("/webhooks/twilio/turn")
async def turn(request: Request):
    form = await _validated_form(request)
    db = get_db()
    conv = await db.conversations.find_one({"external_id": form.get("CallSid")}) if form.get("CallSid") else None
    vr = VoiceResponse()
    if conv is None or conv["status"] != "active":
        vr.say("Sorry, something went wrong with this call. Please call again.", language="en-IN")
        vr.hangup()
        return _twiml(vr)
    language = conv.get("language", "en-IN")
    speech = (form.get("SpeechResult") or "").strip()
    if not speech:
        await _listen(vr, REPROMPT[language], language)
        return _twiml(vr)

    user_turns = sum(1 for t in conv["turns"] if t["role"] == "user")
    if _BYE.search(speech) and user_turns >= 1:
        await _speak(vr, GOODBYE[language], language)
        vr.hangup()
        asyncio.get_running_loop().create_task(_finish(conv["_id"], speech))
        return _twiml(vr)

    task = asyncio.ensure_future(engine.handle_turn(db, conv, speech))
    try:
        result = await asyncio.wait_for(asyncio.shield(task), timeout=settings.WEBHOOK_BUDGET_SEC)
        reply = result["turn"]["text"]
    except TimeoutError:
        logger.warning("Phone turn exceeded {}s budget; finishing in background", settings.WEBHOOK_BUDGET_SEC)
        reply = HOLDING[language]

    if user_turns + 1 >= settings.MAX_PHONE_TURNS:
        await _speak(vr, f"{reply} {GOODBYE[language]}", language)
        vr.hangup()
        asyncio.get_running_loop().create_task(_finish(conv["_id"]))
        return _twiml(vr)
    await _listen(vr, reply, language)
    return _twiml(vr)


async def _finish(conv_id, last_words: str | None = None) -> None:
    """End the call's conversation (brief, follow-up) after the TwiML response has been sent."""
    db = get_db()
    try:
        conv = await db.conversations.find_one({"_id": conv_id})
        if conv and conv["status"] == "active":
            if last_words:
                await db.conversations.update_one(
                    {"_id": conv_id},
                    {"$push": {"turns": {"role": "user", "text": last_words, "at": now(), "intent": "other"}}},
                )
                conv["turns"].append({"role": "user", "text": last_words, "at": now(), "intent": "other"})
            await engine.end_conversation(db, conv)
    except Exception:  # background task: log rather than lose the error
        logger.exception("Failed to finish phone conversation {}", conv_id)


@router.post("/webhooks/twilio/status")
async def call_status(request: Request):
    form = await _validated_form(request)
    if form.get("CallStatus") in {"completed", "failed", "busy", "no-answer", "canceled"} and form.get("CallSid"):
        conv = await get_db().conversations.find_one({"external_id": form["CallSid"], "status": "active"})
        if conv:
            await _finish(conv["_id"])
    return Response(status_code=204)


@router.get("/tts/{token}")
async def tts(token: str):
    audio = integrations.tts_audio(token)
    if audio is None:
        return Response(status_code=404)
    return Response(audio, media_type="audio/wav", headers={"Cache-Control": "no-store"})
