"""Application settings. Every variable is documented in backend/.env.example."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pydantic import Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parent.parent
_INSECURE_DEV_SECRET = "dev-only-insecure-secret-change-me-0000000000"  # noqa: S105 - dev-only, rejected in production


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=BACKEND_DIR / ".env", extra="ignore")

    # ── Runtime ────────────────────────────────────────────────────────
    ENV: str = Field("development", description="development | test | production")
    PUBLIC_URL: str = "http://localhost:8000"  # externally reachable base URL of this API (Twilio callbacks)
    APP_URL: str = ""  # public URL of the web app if it is served elsewhere (e.g. Vercel); defaults to PUBLIC_URL
    DEMO_MODE: bool = False  # public demo: one-click demo sign-ins, demo data seeded into an empty database
    CORS_ORIGINS: str = "http://localhost:5173"  # comma separated; only used outside production
    FRONTEND_DIST: str = str(BACKEND_DIR.parent / "frontend" / "dist")
    LOG_JSON: bool = False
    # Proxies in front of the API that append to X-Forwarded-For (Render: 1). The client IP for rate
    # limits is the entry that many places from the right, which a caller can't forge. 0 = socket peer.
    TRUSTED_PROXY_HOPS: int = 0

    # ── Data ───────────────────────────────────────────────────────────
    MONGODB_URI: str = "mongodb://127.0.0.1:27017/pravas"
    KB_DIR: str = str(BACKEND_DIR / "data" / "kb")

    # ── Auth ───────────────────────────────────────────────────────────
    JWT_SECRET: str = _INSECURE_DEV_SECRET
    SESSION_DAYS: int = 7
    COOKIE_SECURE: bool | None = None  # defaults to True in production
    GOOGLE_CLIENT_ID: str = ""  # Google sign-in (OAuth 2.0 web client); both empty = button hidden
    GOOGLE_CLIENT_SECRET: str = ""

    # ── Email (password reset) ─────────────────────────────────────────
    RESEND_API_KEY: str = ""  # https://resend.com ; empty = reset links are only shown in development
    EMAIL_FROM: str = "Pravas <onboarding@resend.dev>"

    # ── LLM providers (order = fallback chain; only configured ones are used) ──
    LLM_PROVIDERS: str = "anthropic,groq,gemini,featherless,ollama"
    LLM_TIMEOUT_SEC: float = 12.0
    ANTHROPIC_API_KEY: str = ""
    ANTHROPIC_MODEL: str = "claude-opus-5-5"
    ANTHROPIC_EFFORT: str = "low"
    GROQ_API_KEY: str = ""
    GROQ_MODEL: str = "openai/gpt-oss-120b"  # free tier; llama-3.3-70b was retired 2026-08-16
    GEMINI_API_KEY: str = ""
    GEMINI_MODEL: str = "gemini-3.5-flash-lite"  # free tier; 2.5-flash was retired 2026-12-01
    FEATHERLESS_API_KEY: str = ""
    FEATHERLESS_MODEL: str = "google/gemma-3-27b-it"
    OLLAMA_BASE_URL: str = ""  # e.g. http://127.0.0.1:11434 ; empty = disabled
    OLLAMA_MODEL: str = "qwen2.5:3b"

    # ── AI behaviour ───────────────────────────────────────────────────
    RETRIEVAL_MIN_SCORE: float = 2.5  # with MIN_COVERAGE, below this a question is "ungrounded" and logged as a KB gap
    MAX_WEB_TURNS: int = 60
    MAX_PHONE_TURNS: int = 10

    # ── Telephony / messaging (Twilio) ─────────────────────────────────
    TWILIO_ACCOUNT_SID: str = ""
    TWILIO_AUTH_TOKEN: str = ""
    TWILIO_WHATSAPP_FROM: str = ""  # e.g. whatsapp:+14155238886
    TWILIO_VERIFY_SERVICE_SID: str = ""
    TWILIO_VALIDATE_SIGNATURE: bool = True
    WEBHOOK_BUDGET_SEC: float = 13.0  # Twilio waits 15 s for TwiML

    # ── Speech ─────────────────────────────────────────────────────────
    SARVAM_API_KEY: str = ""
    SARVAM_TTS_MODEL: str = "bulbul:v2"
    SARVAM_SPEAKER: str = "anushka"

    # ── Live data ──────────────────────────────────────────────────────
    FX_URL: str = "https://api.frankfurter.dev/v1/latest"
    FX_REFRESH_HOURS: float = 6.0
    FX_ENABLED: bool = True

    # ── Scheduling ─────────────────────────────────────────────────────
    SLOT_START_HOUR: int = 10
    SLOT_END_HOUR: int = 18
    SLOT_MINUTES: int = 30

    @property
    def is_production(self) -> bool:
        return self.ENV.lower() == "production"

    @property
    def is_dev(self) -> bool:
        return self.ENV.lower() == "development"

    @property
    def cookie_secure(self) -> bool:
        return self.is_production if self.COOKIE_SECURE is None else self.COOKIE_SECURE

    @property
    def public_url(self) -> str:
        return self.PUBLIC_URL.rstrip("/")

    @property
    def app_url(self) -> str:
        return (self.APP_URL or self.PUBLIC_URL).rstrip("/")

    @property
    def google_configured(self) -> bool:
        return bool(self.GOOGLE_CLIENT_ID and self.GOOGLE_CLIENT_SECRET)

    @property
    def twilio_configured(self) -> bool:
        return bool(self.TWILIO_ACCOUNT_SID and self.TWILIO_AUTH_TOKEN)

    @model_validator(mode="after")
    def _guard_production(self) -> Settings:
        if not self.JWT_SECRET and not self.is_production:
            self.JWT_SECRET = _INSECURE_DEV_SECRET  # a blank line copied from .env.example
        if self.is_production and (self.JWT_SECRET == _INSECURE_DEV_SECRET or len(self.JWT_SECRET) < 32):
            raise ValueError("JWT_SECRET must be set to a random value of at least 32 characters in production")
        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
