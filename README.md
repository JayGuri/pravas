# Fateh AI

An AI counselling platform for a study-abroad consultancy that sends Indian students to the UK,
Ireland and the UAE. **Priya**, an AI counsellor, talks to students on the **phone** (Twilio, in
English, Hindi or Marathi) or in **web chat**. She answers from a curated knowledge base and
cites her sources. When she doesn't know an answer, she says so and passes the question to a
counsellor. As she talks, she builds a structured lead profile. Every lead gets an **explainable
Hot/Warm/Cold score**. Human counsellors work those leads from a **console** with AI briefs,
transcripts, a live feed, appointments, a knowledge-gap queue and analytics.

It started as a hackathon project built for Fateh Education's problem statement. That build
didn't start, its auth lived in the browser, and the AI never read its own knowledge base (see
[PROJECT_AUDIT.md](PROJECT_AUDIT.md)). This is a full rebuild of the same idea.

## What it does

### Students

- Browse 28 universities, their courses, scholarships and city living costs, with INR conversion
  at live ECB rates. This part is public.
- Chat with Priya by text, or by voice in the browser. Answers come with source chips, and
  questions Priya can't answer are queued for a counsellor instead of guessed.
- See a personal plan: profile completeness, a readiness score with reasons, university fit
  (reach/match/safe) with first-year costs, matched scholarships with caveats, and next steps.
- Book, cancel and download (ICS) a 30-minute session with a counsellor.
- Verify a phone number by OTP to link earlier phone calls to the account.

### Counsellors and admins

- Pipeline overview, plus a lead table with search, filters and sorting.
- Lead detail: the AI brief, the score breakdown, the profile with per-field provenance
  (said on the phone, typed by the student, or set by a counsellor), transcripts, notes, status,
  assignment, WhatsApp messages and appointments.
- A live feed of conversations as they happen (WebSocket).
- Knowledge: answer a gap and Priya can use the answer on her next turn, add entries, or test
  retrieval.
- Appointments agenda, analytics computed from real data, and team management (admin only).

## How the AI works

- **Retrieval, not prompt-stuffing.** The knowledge base is split into 347 chunks and indexed
  with BM25F, with domain and Hinglish synonyms. A coverage gate refuses questions the sources
  don't actually address. Measured on labelled sets: recall@5 is 1.00 on the tuning set and
  0.90 on a held-out set, and 80% of off-topic held-out questions are refused (see
  [TESTING_REPORT.md](TESTING_REPORT.md)).
- **Deterministic first.** Rule-based extraction (English and Hinglish) runs on every turn. On
  the held-out set it reaches precision 1.00 and recall 0.97. Scoring is explainable: intent 40,
  financial 30, timeline 30. The financial part compares the budget with real first-year costs
  for the student's target countries.
- **An LLM chain with an honest fallback.** The engine tries Anthropic
  (`claude-opus-5-5`, with server-side refusal fallbacks) first, then Groq, Gemini, Featherless
  and Ollama. A provider that fails cools down for 60 s. With no provider reachable, Priya runs
  in **rules mode**: she quotes the matching knowledge-base passage and still extracts, scores
  and writes briefs.
- **The phone is treated as an untrusted identity.** Caller ID can be spoofed, so phone calls
  never read back stored profile data. Facts from calls on an account-linked lead can't overwrite
  confirmed fields.

See [ARCHITECTURE.md](ARCHITECTURE.md) for the design decisions, data model and API contract.

## Stack

| Layer | Choice |
|---|---|
| Backend | Python 3.12, FastAPI, PyMongo async, pydantic-settings, bcrypt + JWT in an httpOnly cookie |
| AI | In-process BM25F retrieval, rule NLU, Anthropic SDK + OpenAI-compatible HTTP providers |
| Integrations | Twilio (voice, Verify, WhatsApp), Sarvam TTS, Frankfurter (ECB) FX |
| Frontend | React 19, TypeScript, Vite, Tailwind v4, TanStack Query |
| Data | MongoDB 8 |
| Quality | pytest (real Mongo), Vitest, Playwright, ruff, ESLint, GitHub Actions |

## Run it locally

You need Python 3.12, Node 20 and MongoDB on `127.0.0.1:27017`.

```bash
# Backend
cd backend
python -m venv .venv && . .venv/Scripts/activate     # on macOS/Linux: . .venv/bin/activate
pip install -e ".[dev]"
cp .env.example .env                                  # works as-is for development
python -m scripts.seed --demo                         # staff accounts plus 9 demo students
uvicorn app.main:app --port 8000

# Frontend (second terminal)
cd frontend
npm ci
npm run dev                                           # http://localhost:5173
```

Development sign-ins after seeding:

| Role | Email | Password |
|---|---|---|
| Admin | admin@fateh.example | FatehAdmin#2026 |
| Counsellor | arjun@fateh.example | FatehCounsel#2026 |
| Student | student@fateh.example | FatehStudent#2026 |

These defaults are refused when `ENV=production`. There, set `SEED_ADMIN_PASSWORD`,
`SEED_COUNSELLOR_PASSWORD` and `SEED_STUDENT_PASSWORD`.

**LLM (optional).** Without a key, Priya runs in rules mode. To use a model, set one or more of
`ANTHROPIC_API_KEY`, `GROQ_API_KEY`, `GEMINI_API_KEY`, `FEATHERLESS_API_KEY`, or
`OLLAMA_BASE_URL` (for example `http://127.0.0.1:11434` with `ollama pull qwen2.5:3b`). In
development, phone verification shows the OTP on screen; with Twilio Verify credentials, it
sends a real SMS. Every variable is documented in
[backend/.env.example](backend/.env.example).

## Run it with Docker

```bash
JWT_SECRET=$(openssl rand -hex 32) docker compose up --build -d
docker compose exec -e SEED_ADMIN_PASSWORD=... -e SEED_COUNSELLOR_PASSWORD=... \
  -e SEED_STUDENT_PASSWORD=... app python -m scripts.seed --demo
```

One container serves the API and the built frontend on `http://localhost:8000` (set `APP_PORT`
to change it). It runs as a non-root user with a health check and production settings. Those
settings mean strict security headers, no API docs, and Twilio webhooks that return 503 when the
credentials are missing.
Behind HTTPS, set `COOKIE_SECURE=true`. Behind a reverse proxy, set `FORWARDED_ALLOW_IPS` to the
proxy's address so that rate limits see real client IPs. For a public deployment, set
`PUBLIC_URL`. Twilio's voice webhook is `POST {PUBLIC_URL}/webhooks/twilio/voice`.

## Tests and evals

```bash
cd backend
pytest                                   # 59 tests: units + API against a real Mongo test database
python -m evals.retrieval_eval           # recall@5, MRR, answer/refuse rates (tuning + held-out)
python -m evals.extraction_eval          # field precision/recall (dev + held-out)
OLLAMA_BASE_URL=http://127.0.0.1:11434 pytest -m llm   # live model test (optional)
ruff check . && ruff format --check .

cd ../frontend
npm run typecheck && npm run lint && npm test && npm run build
npm run e2e                              # 4 Playwright journeys against the running backend
```

Tests use the `fateh_test` database (`TEST_MONGODB_URI` overrides it) and refuse to run against
any database whose name doesn't contain "test". CI ([.github/workflows/ci.yml](.github/workflows/ci.yml))
runs the backend lint, tests and eval reports against a Mongo service. It also runs the frontend
checks and builds the Docker image.

## Repository layout

```text
backend/    FastAPI app (app/), knowledge base (data/kb/), seed script, evals, tests
frontend/   React app: public site, student app (/app), staff console (/console), e2e tests
scraper/    the one-off tool that built the knowledge base JSON (not part of the runtime)
*.md        audit, plan, architecture, implementation log, testing report
```

## Known limitations

- **No live calls tested.** The Twilio voice, Verify and WhatsApp paths, and Sarvam TTS, are
  covered by tests with signed requests and mocked HTTP. They have not been run against real
  accounts.
- **Rules mode answers are plain.** Without an LLM, replies quote the best passage verbatim. A
  question comparing two options gets a table excerpt, not a synthesis.
- **Retrieval is lexical.** Paraphrases far from the knowledge base's wording can miss. The
  held-out misses are listed in TESTING_REPORT.md.
- **One instance.** The live feed, rate limiter and TTS cache are in-process. Scaling out
  would need Redis pub/sub.
- **Knowledge base figures** (fees, deadlines, visa costs) are from the original 2025–26 data
  collection and need periodic review. Exchange rates are live.
