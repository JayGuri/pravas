# Pravas

**Pravas** (प्रवास, "journey") is an AI study-abroad counsellor for Indian students heading to the
UK, Ireland and Dubai. **Priya**, the AI counsellor, talks to students on the **phone** (English,
Hindi or Marathi) or in **web chat**. She answers from a curated knowledge base and cites her
sources. When she doesn't know, she says so and passes the question to a human. As she talks,
she builds a structured profile and an **explainable Hot/Warm/Cold lead score**. Counsellors work
those leads from a **console** with AI briefs, transcripts, a live feed, appointments, a
knowledge-gap queue and analytics.

It started as a hackathon project for a study-abroad counselling problem statement and was rebuilt
end to end.

**Live:** [pravas-study.vercel.app](https://pravas-study.vercel.app). It runs on free plans, so the
first request after a quiet spell can take about a minute while the API wakes up.

## Features

**For students**
- Browse 28 universities, courses, scholarships and city living costs, with rupee conversion at
  live ECB rates. No account needed.
- Chat with Priya by text or voice. Answers carry source chips. Questions she can't answer go to a
  counsellor instead of being guessed.
- A personal plan: profile completeness, a readiness score with reasons, reach/match/safe
  university fit with first-year costs, matched scholarships and next steps.
- Book, cancel and add to calendar (ICS) a free 30-minute counsellor session.
- Sign in with email and password or **Google**. **Reset a forgotten password** by email. Verify
  a phone number by OTP to link earlier calls. **Delete the account** and its data at any time.

**For counsellors and admins**
- Pipeline overview, plus a lead table with search, filters and sorting.
- Lead detail: AI brief, score breakdown, per-field provenance (said on a call, typed by the
  student, or set by a counsellor), transcripts, notes, status, assignment, WhatsApp follow-ups
  and appointments.
- A live feed of conversations as they happen.
- A knowledge queue: answer a gap and Priya uses the answer on her next turn.
- Appointments, analytics from real data, team management (admin), and an account page for
  changing passwords.

**For everyone**
- Privacy policy and terms that describe what the code actually stores and shares.
- A 404 page and an error boundary (it reloads once by itself after a deploy).
- Per-page SEO tags, a sitemap and robots.txt, social share cards and installable icons.

## How the AI works

- **Retrieval, not prompt-stuffing.** The knowledge base is split into 347 chunks and indexed with
  BM25F, with domain and Hinglish synonyms. A coverage gate refuses questions the sources don't
  address. On a held-out set: recall@5 0.90, and 80% of off-topic questions are refused.
- **Deterministic first.** Rule-based extraction (English and Hinglish) runs on every turn
  (held-out precision 1.00, recall 0.97). Scoring is explainable: intent 40, financial 30,
  timeline 30. The budget is compared with real first-year costs for each target country.
- **An LLM chain with an honest fallback.** The chain tries Anthropic `claude-opus-5-5` first,
  with server-side refusal fallbacks enabled, then Groq, Gemini, Featherless and Ollama. A
  provider that fails cools down for 60 s. With no provider configured, Priya runs in **rules
  mode**: she quotes the best passage and still extracts, scores and writes briefs.
- **The phone is an untrusted identity.** Caller ID can be spoofed, so calls never read back
  stored profile data. Facts from a call can't overwrite fields the student confirmed.

## Stack

| Layer | Choice |
|---|---|
| Backend | Python 3.12, FastAPI, PyMongo async, bcrypt + JWT in an httpOnly cookie, Google OAuth 2.0 (PKCE) |
| AI | In-process BM25F retrieval, rule NLU, Anthropic SDK + OpenAI-compatible providers |
| Integrations | Twilio (voice, Verify, WhatsApp), Sarvam TTS, Resend email, Frankfurter (ECB) FX |
| Frontend | React 19, TypeScript, Vite, Tailwind v4, TanStack Query |
| Data | MongoDB 8 (Atlas in production) |
| Hosting | Vercel (web app) + Render (API, Docker) |
| Quality | pytest against real Mongo, Vitest, Playwright, ruff, ESLint, GitHub Actions |

## Run it locally

You need Python 3.12, Node 20 and MongoDB on `127.0.0.1:27017`.

```bash
# API
cd backend
python -m venv .venv && . .venv/Scripts/activate     # macOS/Linux: . .venv/bin/activate
pip install -e ".[dev]"
cp .env.example .env                                  # works as-is for development
python -m scripts.seed --demo                         # staff accounts + 9 demo students
uvicorn app.main:app --port 8000

# Web app (second terminal)
cd frontend
npm ci
npm run dev                                           # http://localhost:5173
```

Sign-ins after seeding:

| Role | Email | Password |
|---|---|---|
| Admin | admin@pravas.example | PravasAdmin#2026 |
| Counsellor | arjun@pravas.example | PravasCounsel#2026 |
| Student | student@pravas.example | PravasStudent#2026 |

**Demo mode** is off by default. An admin turns it on with the switch at the top of the console
(or the `DEMO_MODE` env default). It adds one-click "Try as a student / counsellor" buttons to
the sign-in page and creates the sample students if they're missing. The shared accounts are
read-only where it matters: they can't send messages, edit the knowledge base or change leads
that aren't demo data. They can still see every lead, so leave demo mode off once real students
use the site. In development, password-reset links and phone OTPs appear on screen instead of being
sent. Every setting is documented in [backend/.env.example](backend/.env.example).

## Deploy (Vercel + Render + MongoDB Atlas)

The web app is static, so it goes on Vercel. The API keeps a live WebSocket feed, a background
exchange-rate refresher and Twilio webhooks with a 15-second budget, so it runs as a long-lived
container on Render. Vercel proxies `/api` to Render, which keeps sign-in cookies first-party on
your site's domain.

1. **Database.** Create a free MongoDB Atlas cluster. Add a database user. Under Network Access,
   allow `0.0.0.0/0` (Render's free tier has no fixed IP). Copy the connection string and add
   the database name, e.g. `mongodb+srv://user:pass@cluster.xxxxx.mongodb.net/pravas`.
2. **API on Render.** New → Blueprint → choose this repository. [render.yaml](render.yaml)
   creates `pravas-api` from the Dockerfile. When asked, fill in:
   - `MONGODB_URI`: the string from step 1
   - `PUBLIC_URL`: the service's URL as Render shows it, e.g. `https://pravas-api.onrender.com`
     (Render adds a suffix such as `-8leg` when the name is taken)
   - `APP_URL`: your Vercel URL, e.g. `https://pravas.vercel.app` (you can set it after step 3)

   `JWT_SECRET` and `SEED_ADMIN_PASSWORD` are generated for you; the admin password is under
   the service's Environment tab. The first boot creates `admin@pravas.example` with it. Sign in
   and use the switch at the top of the console to turn on the public demo. Check
   `https://pravas-api.onrender.com/api/health/ready`.
3. **Web app on Vercel.** Import the repository and set **Root Directory** to `frontend`. Vite is
   detected, and [frontend/vercel.json](frontend/vercel.json) adds the API proxy, security
   headers and caching. Optional environment variables:
   - `VITE_SITE_URL`: your Vercel URL (absolute links on social share cards)
   - `VITE_LIVE_ORIGIN`: `wss://pravas-api.onrender.com` (Vercel can't proxy WebSockets, so
     the console's live feed connects to the API directly)

   If Render gave your service a different URL, change the three `destination`s in
   `frontend/vercel.json` to match.
4. **Optional extras** (set on Render, then redeploy):
   - *Priya's language model:* `ANTHROPIC_API_KEY` (or `GROQ_API_KEY`, `GEMINI_API_KEY`).
     Without one, Priya runs in rules mode.
   - *Google sign-in:* create an OAuth client ("Web application") in Google Cloud Console. Add
     `{APP_URL}/api/auth/google/callback` as an authorised redirect URI, then set
     `GOOGLE_CLIENT_ID` and `GOOGLE_CLIENT_SECRET`.
   - *Password-reset email:* a [Resend](https://resend.com) API key in `RESEND_API_KEY`. Also
     set `EMAIL_FROM` once you have verified a sending domain. Until then, "Forgot password" is
     hidden in production.
   - *Phone, SMS and WhatsApp:* Twilio credentials (see `.env.example`). Point the number's voice
     webhook at `POST {PUBLIC_URL}/webhooks/twilio/voice`.
5. **Going live with real students:** turn demo mode off from the console, so visitors can't
   sign in to the shared counsellor account.

Render's free plan sleeps after 15 idle minutes, so the first request after a pause takes about
a minute. A paid instance removes that.

**One container instead:** `JWT_SECRET=$(openssl rand -hex 32) docker compose up --build -d` serves
the API and the built web app together on `http://localhost:8000` (production settings, non-root,
health-checked). Seed it with
`docker compose exec -e SEED_ADMIN_PASSWORD=... -e SEED_COUNSELLOR_PASSWORD=... -e SEED_STUDENT_PASSWORD=... app python -m scripts.seed --demo`.

## Tests and evals

```bash
cd backend
pytest                                   # 74 tests: units + API against a real Mongo test database
python -m evals.retrieval_eval           # recall@5, MRR, answer/refuse rates (tuning + held-out)
python -m evals.extraction_eval          # field precision/recall (dev + held-out)
ruff check . && ruff format --check .

cd ../frontend
npm run typecheck && npm run lint && npm test && npm run build
npm run e2e                              # Playwright journeys against a running, seeded API
```

Tests use the `pravas_test` database (`TEST_MONGODB_URI` overrides it) and refuse to run against
any database whose name lacks "test". Google, Resend and Twilio calls are mocked at the HTTP
layer. CI ([.github/workflows/ci.yml](.github/workflows/ci.yml)) runs lint, tests, eval reports,
the frontend checks and a Docker build.

## Repository layout

```text
backend/    FastAPI app (app/), knowledge base (data/kb/), seed script, evals, tests
frontend/   React app: public site, student app (/app), staff console (/console), e2e tests
scraper/    the one-off tool that built the knowledge base JSON (not part of the runtime)
render.yaml Render blueprint for the API; frontend/vercel.json configures the web app
```

## Known limitations

- **Live integrations not exercised against real accounts.** Twilio voice, Verify and WhatsApp,
  Sarvam TTS, Google sign-in and Resend email are covered by tests with signed requests and
  mocked HTTP.
- **Rules-mode answers are plain.** Without an LLM, replies quote the best passage verbatim.
- **Retrieval is lexical.** Paraphrases far from the knowledge base's wording can miss.
- **One API instance.** The live feed, rate limiter and TTS cache are in-process. Scaling out
  would need Redis.
- **Rate limits behind the Vercel proxy** see Vercel's edge address, not each visitor's, so
  per-IP limits (signups, reset requests) are shared per edge. Sign-in limits are also per email.
- **Knowledge base figures** (fees, deadlines, visa costs) come from the 2025–26 data collection
  and need periodic review. Exchange rates are live.
