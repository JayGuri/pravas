# Fateh AI: one image serving the API and the built React app from the same origin.

# ── 1. Build the frontend ────────────────────────────────────────────────
FROM node:20-alpine AS web
WORKDIR /web
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY frontend/ ./
RUN npm run build

# ── 2. Runtime ───────────────────────────────────────────────────────────
# Behind a reverse proxy, set FORWARDED_ALLOW_IPS to the proxy's address so client IPs (used for rate
# limiting) come from X-Forwarded-For; the default trusts no one but localhost.
FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    ENV=production \
    LOG_JSON=true \
    FORWARDED_ALLOW_IPS=127.0.0.1
WORKDIR /srv/backend

# Dependencies first so code changes don't reinstall them.
COPY backend/pyproject.toml ./
RUN python -c "import tomllib; print('\n'.join(tomllib.load(open('pyproject.toml','rb'))['project']['dependencies']))" \
        > /tmp/requirements.txt \
    && pip install -r /tmp/requirements.txt

COPY backend/app ./app
COPY backend/data ./data
COPY backend/scripts ./scripts
COPY --from=web /web/dist /srv/frontend/dist

RUN useradd --system --uid 10001 fateh
USER fateh

EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/api/health', timeout=4)"
CMD ["sh", "-c", "exec uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000} --proxy-headers"]
