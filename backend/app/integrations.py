"""External services: live FX rates, WhatsApp follow-ups, phone verification and Indian-language TTS.

Each integration is optional. When credentials are missing the app says so (health/ready, message
status "skipped") instead of pretending, and the development fallbacks are explicit.
"""

from __future__ import annotations

import asyncio
import base64
import hashlib
import secrets
import time
from datetime import timedelta

import httpx
from loguru import logger

from app.ai.kb import load_kb
from app.config import settings
from app.core import ApiError, iso, now

USD_PER_AED = 3.6725  # the dirham is pegged to the US dollar; ECB/Frankfurter does not publish AED

_http: httpx.AsyncClient | None = None


def http() -> httpx.AsyncClient:
    global _http
    if _http is None:
        _http = httpx.AsyncClient(timeout=10.0)
    return _http


async def aclose() -> None:
    global _http
    if _http is not None:
        await _http.aclose()
        _http = None


# ── FX ───────────────────────────────────────────────────────────────────
_fx: dict = {"rates": dict(load_kb().fallback_fx), "fetched_at": None, "source": "kb_reference_apr_2026"}


def current_fx() -> dict:
    fetched = _fx["fetched_at"]
    stale = fetched is None or (now() - fetched) > timedelta(hours=settings.FX_REFRESH_HOURS * 2)
    return {
        "rates": dict(_fx["rates"]),
        "fetched_at": iso(fetched) if fetched else None,
        "source": _fx["source"],
        "stale": stale,
    }


def fx_rates() -> dict[str, float]:
    return dict(_fx["rates"])


async def refresh_fx(db=None) -> bool:
    """Fetch INR-per-unit rates for GBP, EUR and AED. Persists the last good value in live_metrics."""
    try:
        r = await http().get(settings.FX_URL, params={"base": "INR", "symbols": "GBP,EUR,USD"})
        r.raise_for_status()
        per_inr = r.json()["rates"]
        rates = {
            "GBP": round(1 / per_inr["GBP"], 2),
            "EUR": round(1 / per_inr["EUR"], 2),
            "AED": round(1 / per_inr["USD"] / USD_PER_AED, 2),
        }
    except (httpx.HTTPError, KeyError, ValueError, ZeroDivisionError) as e:
        logger.warning("FX refresh failed: {!r}", e)
        return False
    _fx.update(rates=rates, fetched_at=now(), source="frankfurter_ecb")
    if db is not None:
        await db.live_metrics.update_one(
            {"_id": "fx"},
            {"$set": {"rates": rates, "fetched_at": _fx["fetched_at"], "source": _fx["source"]}},
            upsert=True,
        )
    logger.info("FX refreshed: {}", rates)
    return True


async def load_saved_fx(db) -> None:
    doc = await db.live_metrics.find_one({"_id": "fx"})
    if doc and doc.get("rates"):
        _fx.update(rates=doc["rates"], fetched_at=doc.get("fetched_at"), source=doc.get("source", "saved"))


async def fx_loop(db) -> None:
    while True:
        await refresh_fx(db)
        await asyncio.sleep(settings.FX_REFRESH_HOURS * 3600)


# ── WhatsApp (Twilio) ───────────────────────────────────────────────────
def whatsapp_configured() -> bool:
    return settings.twilio_configured and bool(settings.TWILIO_WHATSAPP_FROM)


async def send_whatsapp(to_phone: str, body: str) -> tuple[str, str | None]:
    """Returns (status, error) where status is sent | failed | skipped."""
    if not whatsapp_configured():
        return "skipped", "WhatsApp is not configured (TWILIO_* settings)"
    url = f"https://api.twilio.com/2010-04-01/Accounts/{settings.TWILIO_ACCOUNT_SID}/Messages.json"
    try:
        r = await http().post(
            url,
            auth=(settings.TWILIO_ACCOUNT_SID, settings.TWILIO_AUTH_TOKEN),
            data={"From": settings.TWILIO_WHATSAPP_FROM, "To": f"whatsapp:{to_phone}", "Body": body},
        )
    except httpx.HTTPError as e:
        return "failed", f"connection error: {e!r}"
    if r.status_code >= 300:
        return "failed", f"Twilio {r.status_code}: {r.text[:200]}"
    return "sent", None


# ── Phone verification (Twilio Verify, with an explicit dev fallback) ───────
def verify_configured() -> bool:
    return settings.twilio_configured and bool(settings.TWILIO_VERIFY_SERVICE_SID)


_dev_codes: dict[str, tuple[str, float, int]] = {}  # phone -> (sha256(code), expires_at, attempts)


def _hash(code: str) -> str:
    return hashlib.sha256(code.encode()).hexdigest()


async def start_phone_verification(phone: str) -> dict:
    if verify_configured():
        url = f"https://verify.twilio.com/v2/Services/{settings.TWILIO_VERIFY_SERVICE_SID}/Verifications"
        try:
            r = await http().post(
                url,
                auth=(settings.TWILIO_ACCOUNT_SID, settings.TWILIO_AUTH_TOKEN),
                data={"To": phone, "Channel": "sms"},
            )
        except httpx.HTTPError as e:
            raise ApiError(502, "sms_failed", "Couldn't send the verification code. Try again shortly.") from e
        if r.status_code >= 300:
            logger.warning("Twilio Verify start failed {}: {}", r.status_code, r.text[:200])
            raise ApiError(502, "sms_failed", "Couldn't send the verification code to that number.")
        return {"sent": True, "channel": "sms"}
    if not settings.is_dev:
        raise ApiError(503, "phone_verification_unavailable", "Phone verification isn't configured on this server.")
    code = f"{secrets.randbelow(1_000_000):06d}"
    _dev_codes[phone] = (_hash(code), time.monotonic() + 600, 0)
    logger.info("Dev phone verification code issued for {}", phone)
    return {"sent": True, "channel": "dev", "dev_code": code}


async def check_phone_verification(phone: str, code: str) -> bool:
    if verify_configured():
        url = f"https://verify.twilio.com/v2/Services/{settings.TWILIO_VERIFY_SERVICE_SID}/VerificationCheck"
        try:
            r = await http().post(
                url, auth=(settings.TWILIO_ACCOUNT_SID, settings.TWILIO_AUTH_TOKEN), data={"To": phone, "Code": code}
            )
        except httpx.HTTPError as e:
            raise ApiError(502, "verify_failed", "Couldn't check the code. Try again shortly.") from e
        return r.status_code == 200 and r.json().get("status") == "approved"
    entry = _dev_codes.get(phone)
    if not entry:
        return False
    digest, expires, attempts = entry
    if time.monotonic() > expires or attempts >= 5:
        _dev_codes.pop(phone, None)
        return False
    if secrets.compare_digest(digest, _hash(code)):
        _dev_codes.pop(phone, None)
        return True
    _dev_codes[phone] = (digest, expires, attempts + 1)
    return False


# ── Text-to-speech (Sarvam, optional; Twilio's built-in voices otherwise) ─────
TWILIO_VOICES = {
    "en-IN": "Google.en-IN-Standard-A",
    "hi-IN": "Google.hi-IN-Standard-A",
    "mr-IN": "Google.mr-IN-Standard-A",
}
_tts_cache: dict[str, tuple[bytes, float]] = {}


def tts_configured() -> bool:
    return bool(settings.SARVAM_API_KEY)


async def synthesize(text: str, language: str) -> str | None:
    """Synthesise speech with Sarvam and return a short-lived token for GET /tts/{token}; None on failure."""
    if not tts_configured():
        return None
    try:
        r = await http().post(
            "https://api.sarvam.ai/text-to-speech",
            headers={"api-subscription-key": settings.SARVAM_API_KEY},
            json={
                "inputs": [text[:1500]],
                "target_language_code": language,
                "speaker": settings.SARVAM_SPEAKER,
                "model": settings.SARVAM_TTS_MODEL,
            },
            timeout=6.0,
        )
        r.raise_for_status()
        audio = base64.b64decode(r.json()["audios"][0])
    except (httpx.HTTPError, KeyError, IndexError, ValueError) as e:
        logger.warning("Sarvam TTS failed: {!r}", e)
        return None
    cutoff = time.monotonic()
    for k in [k for k, (_, exp) in _tts_cache.items() if exp < cutoff]:
        _tts_cache.pop(k, None)
    token = secrets.token_urlsafe(16)
    _tts_cache[token] = (audio, time.monotonic() + 300)
    return token


def tts_audio(token: str) -> bytes | None:
    entry = _tts_cache.get(token)
    if not entry or entry[1] < time.monotonic():
        return None
    return entry[0]


# ── Email (Resend) ──────────────────────────────────────────────────────
def email_configured() -> bool:
    return bool(settings.RESEND_API_KEY)


async def send_email(to: str, subject: str, text: str) -> bool:
    """Send a plain-text email. Returns False (and logs) on failure rather than raising."""
    try:
        r = await http().post(
            "https://api.resend.com/emails",
            headers={"Authorization": f"Bearer {settings.RESEND_API_KEY}"},
            json={"from": settings.EMAIL_FROM, "to": [to], "subject": subject, "text": text},
        )
    except httpx.HTTPError as e:
        logger.warning("Email send failed: {}", e)
        return False
    if r.status_code >= 300:
        logger.warning("Email send failed {}: {}", r.status_code, r.text[:200])
        return False
    return True


# ── Google sign-in (OAuth 2.0 authorization code + PKCE) ────────────────
GOOGLE_AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
GOOGLE_TOKEN_URL = "https://oauth2.googleapis.com/token"  # noqa: S105 - a URL, not a secret
GOOGLE_USERINFO_URL = "https://openidconnect.googleapis.com/v1/userinfo"


async def google_profile(code: str, verifier: str, redirect_uri: str) -> dict:
    """Exchange an authorization code for the user's OpenID profile (sub, email, email_verified, name).

    The tokens come straight from Google over TLS, so the userinfo response is trusted without
    separately verifying the ID token's signature (OpenID Connect Core 3.1.3.7).
    """
    r = await http().post(
        GOOGLE_TOKEN_URL,
        data={
            "code": code,
            "client_id": settings.GOOGLE_CLIENT_ID,
            "client_secret": settings.GOOGLE_CLIENT_SECRET,
            "redirect_uri": redirect_uri,
            "grant_type": "authorization_code",
            "code_verifier": verifier,
        },
    )
    if r.status_code != 200 or "access_token" not in r.json():
        raise ValueError(f"token exchange failed: {r.status_code} {r.text[:200]}")
    u = await http().get(GOOGLE_USERINFO_URL, headers={"Authorization": f"Bearer {r.json()['access_token']}"})
    if u.status_code != 200:
        raise ValueError(f"userinfo failed: {u.status_code}")
    profile = u.json()
    if not profile.get("sub") or not profile.get("email"):
        raise ValueError("profile missing sub/email")
    return profile
