"""FastAPI application: API under /api, Twilio webhooks at the root, and the built SPA for everything else."""

from __future__ import annotations

import asyncio
import contextlib
import time
import uuid
from contextlib import asynccontextmanager
from html import escape
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse, PlainTextResponse, Response
from loguru import logger
from starlette.exceptions import HTTPException as StarletteHTTPException

from app import db as database
from app import integrations
from app.ai import llm
from app.ai.kb import load_kb
from app.ai.retrieval import get_index
from app.config import settings
from app.core import ApiError, api_error_handler, configure_logging, error_body
from app.routes import auth, catalog, console, student, telephony


@asynccontextmanager
async def lifespan(_: FastAPI):
    configure_logging()
    kb = load_kb()
    db = await database.connect()
    await console.reload_custom_entries(db)
    get_index()  # build the retrieval index before the first request
    await console.load_site_settings(db)
    await _bootstrap_if_empty(db)
    await integrations.load_saved_fx(db)
    fx_task = asyncio.create_task(integrations.fx_loop(db)) if settings.FX_ENABLED else None
    logger.info(
        "Pravas ready: {} KB chunks, LLM providers: {}",
        len(kb.chunks),
        llm.configured_providers() or "none (deterministic mode)",
    )
    yield
    if fx_task:
        fx_task.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await fx_task
    await llm.aclose()
    await integrations.aclose()
    await database.disconnect()


async def _bootstrap_if_empty(db) -> None:
    """A fresh deploy has an empty database: create the admin (and, in demo mode, the demo data) once."""
    if await db.users.count_documents({}):
        return
    if settings.DEMO_MODE:
        await console.ensure_demo_data(db)
        return
    from scripts.seed import seed_staff  # noqa: PLC0415 - only needed on first boot

    try:
        await seed_staff(db, admin_only=True)
        logger.info("First boot: created admin@pravas.example")
    except SystemExit as e:  # the seed refuses to run without SEED_ADMIN_PASSWORD in production
        logger.error("Admin not created: {}", e)


app = FastAPI(
    title="Pravas",
    version="2.0.0",
    lifespan=lifespan,
    docs_url="/api/docs" if not settings.is_production else None,
    openapi_url="/api/openapi.json" if not settings.is_production else None,
)

if not settings.is_production:
    app.add_middleware(
        CORSMiddleware,
        allow_origins=[o.strip() for o in settings.CORS_ORIGINS.split(",") if o.strip()],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

CSP = (
    "default-src 'self'; img-src 'self' data: blob: https:; style-src 'self' 'unsafe-inline'; "
    "font-src 'self' data:; script-src 'self'; connect-src 'self' ws: wss:; media-src 'self' blob:; "
    "frame-ancestors 'none'; base-uri 'self'; form-action 'self'"
)


@app.middleware("http")
async def request_context(request: Request, call_next):
    request_id = request.headers.get("X-Request-ID") or uuid.uuid4().hex[:12]
    request.state.request_id = request_id
    started = time.perf_counter()
    try:
        response = await call_next(request)
    except Exception:
        logger.exception("Unhandled error {} {} [{}]", request.method, request.url.path, request_id)
        response = JSONResponse(error_body("internal_error", f"Something went wrong (ref {request_id})."), 500)
    elapsed = (time.perf_counter() - started) * 1000
    response.headers["X-Request-ID"] = request_id
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Permissions-Policy"] = "camera=(), geolocation=(), microphone=(self)"
    if settings.is_production:
        response.headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"
        if not request.url.path.startswith("/api/docs"):
            response.headers["Content-Security-Policy"] = CSP
    if request.url.path.startswith("/api/"):
        response.headers.setdefault("Cache-Control", "no-store")
    if not request.url.path.startswith(("/assets/", "/api/health")):
        logger.info(
            "{} {} → {} in {:.0f} ms [{}]", request.method, request.url.path, response.status_code, elapsed, request_id
        )
    return response


app.add_exception_handler(ApiError, api_error_handler)


@app.exception_handler(RequestValidationError)
async def validation_handler(_: Request, exc: RequestValidationError):
    fields: dict[str, str] = {}
    for err in exc.errors():
        loc = [str(p) for p in err.get("loc", []) if p not in ("body", "query", "path")]
        fields[".".join(loc) or "request"] = err.get("msg", "Invalid value").removeprefix("Value error, ")
    return JSONResponse(error_body("validation_error", "Please check the highlighted fields.", fields), 422)


@app.exception_handler(StarletteHTTPException)
async def http_error_handler(_: Request, exc: StarletteHTTPException):
    code = {404: "not_found", 405: "method_not_allowed"}.get(exc.status_code, "http_error")
    message = "Not found" if exc.status_code == 404 else str(exc.detail)
    return JSONResponse(error_body(code, message), exc.status_code)


# ── Health ──────────────────────────────────────────────────────────────
@app.get("/api/health", tags=["health"])
async def health():
    return {"status": "ok"}


@app.get("/api/health/ready", tags=["health"])
async def ready():
    mongo = await database.ping()
    fx = integrations.current_fx()
    return JSONResponse(
        {
            "status": "ready" if mongo else "degraded",
            "checks": {"mongodb": "ok" if mongo else "unreachable"},
            "integrations": {
                "llm": llm.configured_providers(),
                "twilio": settings.twilio_configured,
                "whatsapp": integrations.whatsapp_configured(),
                "phone_verify": "twilio"
                if integrations.verify_configured()
                else ("dev_code" if settings.is_dev else "off"),
                "tts": "sarvam" if integrations.tts_configured() else "twilio_voices",
                "fx": {"source": fx["source"], "stale": fx["stale"]},
                "google_sign_in": settings.google_configured,
                "email": "resend" if integrations.email_configured() else "off",
                "demo_mode": settings.DEMO_MODE,
            },
            "kb": {"chunks": len(load_kb().chunks), "universities": len(load_kb().universities)},
        },
        status_code=200 if mongo else 503,
    )


for r in (auth.router, student.router, catalog.router, console.router):
    app.include_router(r, prefix="/api")
app.include_router(telephony.router)


@app.api_route("/api/{path:path}", methods=["GET", "POST", "PUT", "PATCH", "DELETE"], include_in_schema=False)
async def api_not_found(path: str):
    return JSONResponse(error_body("not_found", f"No API route /api/{path}"), 404)


# ── Crawlers ────────────────────────────────────────────────────────────
PUBLIC_PATHS = ("/", "/universities", "/scholarships", "/costs", "/signup", "/login", "/privacy", "/terms")


@app.get("/robots.txt", include_in_schema=False)
def robots():
    return PlainTextResponse(
        "User-agent: *\nDisallow: /app\nDisallow: /console\nDisallow: /api/\n"
        f"Sitemap: {settings.app_url}/sitemap.xml\n",
        headers={"Cache-Control": "public, max-age=86400"},
    )


@app.get("/sitemap.xml", include_in_schema=False)
def sitemap():
    paths = [*PUBLIC_PATHS, *(f"/universities/{u['id']}" for u in load_kb().universities)]
    urls = "".join(f"<url><loc>{escape(settings.app_url + p)}</loc></url>" for p in paths)
    xml = f'<?xml version="1.0" encoding="UTF-8"?><urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">{urls}</urlset>'
    return Response(xml, media_type="application/xml", headers={"Cache-Control": "public, max-age=86400"})


# ── SPA ─────────────────────────────────────────────────────────────────
DIST = Path(settings.FRONTEND_DIST)
SHELL_ROUTES = {"login", "signup", "forgot-password", "reset-password", "app", "console"}


@app.api_route("/{path:path}", methods=["GET", "HEAD"], include_in_schema=False)
def spa(path: str):
    if not DIST.is_dir():
        return JSONResponse(
            error_body(
                "frontend_not_built",
                "The web app isn't built. Run `npm run build` in frontend/ or use the Vite dev server.",
            ),
            404,
        )
    candidate = (DIST / path).resolve()
    if path and candidate.is_file() and DIST.resolve() in candidate.parents:
        cache = "public, max-age=31536000, immutable" if path.startswith("assets/") else "no-cache"
        return FileResponse(candidate, headers={"Cache-Control": cache})
    # Same routing as frontend/vercel.json: prerendered page, then the app shell, then a real 404.
    page = candidate / "index.html"
    if page.is_file() and (page == DIST.resolve() / "index.html" or DIST.resolve() in candidate.parents):
        return FileResponse(page, headers={"Cache-Control": "no-cache"})
    if path.split("/")[0] in SHELL_ROUTES:
        return FileResponse(DIST / "shell.html", headers={"Cache-Control": "no-cache"})
    return FileResponse(DIST / "404.html", 404, headers={"Cache-Control": "no-cache"})
