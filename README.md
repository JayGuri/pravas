<div align="center">

# Pravas

**An AI study-abroad counsellor that answers from sources, knows when to stop, and hands every lead to a human with the reasoning attached.**

[![CI](https://github.com/JayGuri/pravas/actions/workflows/ci.yml/badge.svg)](https://github.com/JayGuri/pravas/actions/workflows/ci.yml)
[![Live site](https://img.shields.io/badge/live-pravas--study.vercel.app-14213a)](https://pravas-study.vercel.app)
![Python](https://img.shields.io/badge/python-3.12-3776ab)
![React](https://img.shields.io/badge/react-19-149eca)
![MongoDB](https://img.shields.io/badge/mongodb-8-47a248)
[![License: MIT](https://img.shields.io/badge/license-MIT-94691f)](LICENSE)

[Live site](https://pravas-study.vercel.app) · [How Priya works](#how-priya-works) · [Architecture](#architecture) · [Run it locally](#run-it-locally) · [Deploy](#deploy)

<img src="docs/screenshots/landing.png" alt="Pravas landing page: a sample conversation with Priya next to the student profile it builds" width="100%">

</div>

---

**Pravas** (प्रवास, "journey") helps Indian students plan a degree in the **UK, Ireland or Dubai**.
Its AI counsellor, **Priya**, talks to students in **web chat** or on the **phone** in English,
Hindi or Marathi. She answers from a curated knowledge base and cites each source. When the
sources don't cover a question, she says so and routes it to a person. While she talks, she
builds a structured student profile and an **explainable Hot/Warm/Cold lead score**.
Counsellors pick up from there in a **console** with AI briefs, transcripts, a live feed,
appointments, a knowledge-gap queue and analytics.

It began as a hackathon entry for a study-abroad counselling problem statement and was rebuilt
end to end into a deployed product.

> **Try it:** open [pravas-study.vercel.app](https://pravas-study.vercel.app), create an account and
> talk to Priya. The API runs on a free plan that sleeps when idle, so the first request after a
> quiet spell can take about a minute.

## Contents

- [The problem](#the-problem)
- [What it does](#what-it-does)
- [Screenshots](#screenshots)
- [How Priya works](#how-priya-works)
- [Evaluation](#evaluation)
- [Architecture](#architecture)
- [Security and privacy](#security-and-privacy)
- [Tech stack](#tech-stack)
- [Run it locally](#run-it-locally)
- [Configuration](#configuration)
- [Deploy](#deploy)
- [Tests and quality](#tests-and-quality)
- [Design decisions](#design-decisions)
- [Known limitations](#known-limitations)
- [Repository layout](#repository-layout)
- [License](#license)

## The problem

Study-abroad counselling firms get far more enquiries than counsellors can call. Most first
conversations repeat the same questions: fees, living costs, visas, English tests, scholarships.
Counsellors then have to work out, from scattered notes, which students are serious, funded and
close to an intake. Two things make automating that hard:

1. **Wrong answers are expensive.** A made-up fee or visa rule can cost a student lakhs of rupees.
   A chatbot that sounds confident without a source is worse than none.
2. **Lead quality has to be explainable.** A counsellor won't trust "score: 82" without knowing
   why, and the reasons decide who gets a call today.

Pravas answers only from a checked knowledge base and refuses what the sources don't cover. It
turns every conversation into a structured profile and a score whose every point has a reason.

## What it does

### For students

| | |
|---|---|
| **Explore without an account** | 28 universities, their courses, fees and entry requirements, scholarships, and city living costs. Rupee figures use live ECB exchange rates. |
| **Talk to Priya** | Text or voice input, with source chips on every factual answer. A question the sources don't cover goes to a counsellor rather than being guessed. |
| **A plan that updates as you talk** | Profile completeness, a readiness score with its reasons, reach/match/safe university fit with first-year costs, matched scholarships and next steps. |
| **Book a person** | A free 30-minute counsellor session, with calendar (ICS) export and cancellation. |
| **Phone** | Call in, pick English, Hindi or Marathi, and talk to the same Priya. Calls and web chats share one profile once the number is verified. |
| **Own your account** | Email and password or Google sign-in, password reset by email, phone verification by OTP, and account deletion that removes the student's data. |

### For counsellors and admins

| | |
|---|---|
| **Overview** | Hot leads to call first, new leads this week, conversations today and unanswered questions. |
| **Leads** | Search, filters and sorting across the pipeline. |
| **Lead detail** | An AI brief per conversation, the score breakdown, where each field came from (said on a call, typed by the student, or set by a counsellor), transcripts, notes, status, owner, WhatsApp follow-ups and appointments. |
| **Live feed** | Conversations as they happen, over a WebSocket. |
| **Knowledge queue** | Questions Priya couldn't answer. A counsellor's answer becomes a knowledge-base entry Priya uses on her next turn. |
| **Analytics and team** | Activity, lead mix, channels, pipeline and topics from real data. Admins manage staff accounts and the public demo switch. |

## Screenshots

<table>
  <tr>
    <td width="50%"><img src="docs/screenshots/student-chat.png" alt="Chat with Priya, with source chips under each answer and the profile she has noted"><br><sub><b>Chat.</b> Answers quote the knowledge base and cite it. The side panel shows what Priya has noted.</sub></td>
    <td width="50%"><img src="docs/screenshots/student-dashboard.png" alt="Student plan with profile completeness, readiness score and its reasons"><br><sub><b>Student plan.</b> Completeness, a readiness score with every reason, and university fit.</sub></td>
  </tr>
  <tr>
    <td><img src="docs/screenshots/console-lead-detail.png" alt="Lead detail with AI brief, field table, next actions, shortlist and score breakdown"><br><sub><b>Lead detail.</b> The brief, the score with its reasons, next actions and a suggested shortlist.</sub></td>
    <td><img src="docs/screenshots/console-overview.png" alt="Console overview with hot leads to call and pipeline numbers"><br><sub><b>Console overview.</b> Hot leads first, plus the admin's demo-mode switch.</sub></td>
  </tr>
  <tr>
    <td><img src="docs/screenshots/console-leads.png" alt="Lead table with search, filters, scores and statuses"><br><sub><b>Leads.</b> Search, filter and sort by score, status, channel and owner.</sub></td>
    <td><img src="docs/screenshots/console-analytics.png" alt="Analytics with daily activity, lead classification and channel mix"><br><sub><b>Analytics.</b> Activity, lead mix and channels over 7, 30 or 90 days.</sub></td>
  </tr>
  <tr>
    <td><img src="docs/screenshots/university-detail.png" alt="University page with courses, fees and entry requirements"><br><sub><b>University page.</b> Courses with fees, IELTS and minimum marks, and first-year cost in rupees.</sub></td>
    <td><img src="docs/screenshots/cost-calculator.png" alt="Cost calculator for tuition plus living costs in rupees"><br><sub><b>Cost calculator.</b> Tuition plus living costs at current exchange rates.</sub></td>
  </tr>
  <tr>
    <td><img src="docs/screenshots/console-knowledge.png" alt="Knowledge queue of questions Priya could not answer"><br><sub><b>Knowledge queue.</b> What Priya couldn't answer, ready for a counsellor.</sub></td>
    <td><img src="docs/screenshots/universities.png" alt="University list with filters"><br><sub><b>Universities.</b> 28 universities across three countries.</sub></td>
  </tr>
</table>

<p align="center">
  <img src="docs/screenshots/mobile-chat.png" alt="Chat on a phone" width="260">
  &nbsp;&nbsp;
  <img src="docs/screenshots/mobile-landing.png" alt="Landing page on a phone" width="260">
</p>

## How Priya works

Every student message goes through the same pipeline, whether it arrives from the web or the
phone:

```mermaid
flowchart LR
    M[Student message] --> X[Rule-based extraction<br/>English + Hinglish]
    X --> P[(Profile with<br/>per-field provenance)]
    M --> R[BM25F retrieval<br/>347 chunks]
    R --> G{Coverage gate:<br/>do the sources<br/>answer this?}
    G -- no --> Q[Say so, log a<br/>knowledge gap]
    G -- yes --> L{LLM available?}
    L -- yes --> A[Grounded answer<br/>from the passages]
    L -- no --> S[Rules mode: quote the<br/>best passage]
    P --> SC[Explainable score<br/>Intent 40 + Financial 30 + Timeline 30]
    A --> O[Reply + source chips]
    S --> O
    Q --> O
```

**Retrieval, not prompt-stuffing.** The knowledge base (universities, courses, costs, visas,
scholarships and FAQs) is split into 347 chunks and indexed with BM25F, with field weights,
domain synonyms and Hinglish variants ("kitna kharcha", "fees kitni hai"). Only the top passages
reach the model, so answers stay tied to sources the student can see.

**A coverage gate decides whether to answer at all.** Before answering, Priya checks how much of
the question the best passage actually covers. Below the threshold she says she doesn't know,
tells the student a counsellor will follow up, and files the question in the knowledge queue. A
counsellor's answer becomes a new entry she uses from the next turn.

**Deterministic first.** Extraction of names, marks, budgets, intakes, test scores, target
countries and courses is rule-based and runs on every turn in English and Hinglish. It works with
or without a language model, and each field records where it came from: a call, the student's own
edit, or a counsellor. Facts from a call never overwrite what the student confirmed.

**An LLM chain with an honest fallback.** When a provider is configured, Priya writes the answer
from the retrieved passages. The chain tries Anthropic `claude-opus-5-5` first, with server-side
refusal fallbacks enabled, then Groq, Gemini, Featherless and Ollama. A failing provider cools
down for 60 seconds. With no provider at all, Priya runs in **rules mode**: she quotes the most
relevant passage, choosing it by IDF-weighted overlap that counts title matches twice, and still
extracts, scores and writes briefs. The live demo uses the free Gemini and Groq tiers.

**Explainable scoring.** Every point comes with a sentence a counsellor can read:

| Component | Points | What earns them |
|---|---:|---|
| Intent | 40 | A specific course and country, level and field known, English test progress, asking for a counsellor, an engaged conversation |
| Financial | 30 | A stated budget, compared with real first-year costs (tuition plus living, at live exchange rates) for the student's target countries; scholarship fit from academic marks |
| Timeline | 30 | A chosen intake, how soon it is, readiness to apply, a booked session |

Hot is 70 and above, Warm 40 to 69, Cold below 40, the tiers from the original problem statement.

**Briefs.** When a conversation ends, Priya writes a brief for the counsellor: a summary, the
student's persona and mood, recommended next actions, a reach/match/safe shortlist and what is
still unknown. The rules-based version is always available, and an LLM rewrites it when
configured.

**The phone is an untrusted identity.** Caller ID can be spoofed, so a call never reads back
stored profile data, and a phone number links to an account only after OTP verification.

## Evaluation

The retrieval and extraction layers have their own eval sets, split into a tuning set and a
held-out set that was not used while tuning. CI runs both on every push.

| Retrieval (`python -m evals.retrieval_eval`) | Tuning (65 questions) | Held-out (25 questions) |
|---|---:|---:|
| recall@5 | 1.00 | 0.90 |
| MRR | 0.91 | 0.79 |
| Answerable questions answered | 1.00 | 0.95 |
| Off-topic questions refused | 1.00 | 0.80 |
| Rules mode quotes the right passage | 0.94 | 0.70 |

| Extraction (`python -m evals.extraction_eval`) | Dev (48 messages) | Held-out (20 messages) |
|---|---:|---:|
| Field precision | 1.00 | 1.00 |
| Field recall | 1.00 | 0.97 |

The held-out misses are printed by the eval, for example *"my degree is only 3 years, can I
still apply for masters in UK"*, which the lexical index matches to the wrong page.

## Architecture

```mermaid
flowchart TB
    subgraph Browser
        W[React app<br/>public site · /app · /console]
    end
    subgraph Vercel
        V[Static build + edge rewrites<br/>security headers]
    end
    subgraph Render["Render (Docker)"]
        API[FastAPI<br/>auth · chat · console · catalog]
        ENG[Priya engine<br/>NLU · retrieval · scoring · briefs]
        LIVE[Live feed<br/>WebSocket]
        FX[FX refresher<br/>ECB rates]
    end
    DB[(MongoDB Atlas)]
    LLM[LLM providers<br/>Anthropic first]
    TW[Twilio<br/>voice · Verify · WhatsApp]
    G[Google OAuth]
    E[Resend email]

    W -- "/api/* (same origin)" --> V --> API
    W -. "wss:// with a one-minute ticket" .-> LIVE
    API --> ENG --> DB
    API --> DB
    ENG --> LLM
    TW -- "signed webhooks" --> API
    API --> G
    API --> E
    FX --> DB
```

- **The web app is static** and served by Vercel. Vercel rewrites `/api/*` to the API, so the
  session cookie stays first-party on the site's own domain.
- **The API is a long-lived container.** It holds the live WebSocket feed, a background exchange
  rate refresher and Twilio webhooks with a 15-second budget, none of which suit serverless
  functions.
- **The live feed can't go through Vercel**, which doesn't proxy WebSockets. The console fetches a
  signed, single-purpose ticket valid for 60 seconds and connects to the API directly.
- **One database.** MongoDB holds users, leads, conversations, appointments, knowledge gaps,
  custom knowledge entries, outbound messages, password resets and site settings, with TTL and
  unique indexes where they matter.

## Security and privacy

- **Sessions:** bcrypt password hashes and a JWT in an `httpOnly`, `Secure`, `SameSite=Lax`
  cookie. Changing or resetting a password bumps a session version, which signs out every other
  device. Deactivating a user ends their sessions immediately.
- **Google sign-in:** authorization code flow with PKCE (S256) and a signed state cookie. An
  account links to Google only through a verified email, and an unverified self-signup with the
  same address loses its password, so it can't be used to take over the account.
- **Password reset:** single-use tokens, stored only as SHA-256 hashes, that expire after 30
  minutes through a TTL index.
- **Rate limiting:** on sign-in, chat, signups, resets and phone verification. Client IPs come from
  a configured number of trusted proxy hops, so a forged `X-Forwarded-For` can't dodge the limits.
- **Webhooks:** every Twilio request is checked against its signature.
- **Headers:** a strict Content Security Policy, HSTS, `X-Frame-Options: DENY`, a referrer policy
  and a permissions policy, on both Vercel and the API.
- **Demo mode** is off by default. When an admin turns it on, the shared demo accounts can look
  around but can't send messages, edit the knowledge base or change real students' leads, and
  turning it off signs them out.
- **Data rights:** students can delete their account, which removes their lead, conversations,
  appointments and messages. The [privacy policy](https://pravas-study.vercel.app/privacy)
  describes what the code actually stores and shares.

## Tech stack

| Layer | Choice |
|---|---|
| Backend | Python 3.12, FastAPI, PyMongo (async), Pydantic v2, bcrypt, PyJWT, httpx, loguru |
| AI | In-process BM25F retrieval, rule-based NLU, Anthropic SDK plus OpenAI-compatible providers |
| Integrations | Twilio (voice, Verify, WhatsApp), Sarvam TTS, Google OAuth 2.0, Resend, Frankfurter (ECB rates) |
| Frontend | React 19, TypeScript, Vite, Tailwind CSS v4, TanStack Query, React Router |
| Data | MongoDB 8 (Atlas in production) |
| Hosting | Vercel (web app), Render (API in Docker) |
| Quality | pytest against a real MongoDB, Vitest, Playwright, ruff, ESLint, GitHub Actions |

## Run it locally

You need Python 3.12, Node 20 or later, and MongoDB listening on `127.0.0.1:27017`.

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

Sign-ins after seeding (development only; production refuses these defaults):

| Role | Email | Password |
|---|---|---|
| Admin | admin@pravas.example | PravasAdmin#2026 |
| Counsellor | arjun@pravas.example | PravasCounsel#2026 |
| Student | student@pravas.example | PravasStudent#2026 |

In development, password-reset links and phone OTPs appear on screen instead of being sent.

**One container instead.** `JWT_SECRET=$(openssl rand -hex 32) docker compose up --build -d` serves
the API and the built web app together on `http://localhost:8000` with production settings,
as a non-root user, with a health check. To seed it:
`docker compose exec -e SEED_ADMIN_PASSWORD=... -e SEED_COUNSELLOR_PASSWORD=... -e SEED_STUDENT_PASSWORD=... app python -m scripts.seed --demo`.

## Configuration

Every setting is documented in [backend/.env.example](backend/.env.example). The ones that matter
most:

| Variable | Purpose |
|---|---|
| `MONGODB_URI` | Connection string, including the database name |
| `JWT_SECRET` | Signs sessions and tickets. Required in production |
| `PUBLIC_URL` / `APP_URL` | The API's own URL (webhooks) and the web app's URL (redirects, allowed origins) |
| `DEMO_MODE` | Default for the public demo switch. The console's switch overrides it |
| `TRUSTED_PROXY_HOPS` | How many proxies append to `X-Forwarded-For` (1 on Render) |
| `ANTHROPIC_API_KEY` | Turns on LLM answers and briefs. Free alternatives: `GEMINI_API_KEY` (Gemini 3.5 Flash-Lite), `GROQ_API_KEY` (gpt-oss-120b) |
| `GOOGLE_CLIENT_ID` / `GOOGLE_CLIENT_SECRET` | Turns on Google sign-in |
| `RESEND_API_KEY` / `EMAIL_FROM` | Turns on password-reset email |
| `TWILIO_*` | Turns on phone calls, SMS verification and WhatsApp |

The web app reads `VITE_SITE_URL` (absolute links on share cards) and `VITE_LIVE_ORIGIN` (the
API's `wss://` origin for the live feed) at build time.

## Deploy

The live site runs on free plans: Vercel for the web app, Render for the API and MongoDB Atlas.

1. **Database.** Create a free MongoDB Atlas cluster and a database user with the read-and-write
   role. Under Network Access, allow `0.0.0.0/0`, because Render's free plan has no fixed IP.
   Copy the connection string and add the database name, for example
   `mongodb+srv://user:pass@cluster.xxxxx.mongodb.net/pravas`.
2. **API on Render.** Choose New, then Blueprint, and pick this repository.
   [render.yaml](render.yaml) creates `pravas-api` from the Dockerfile. When asked, fill in:
   - `MONGODB_URI`: the string from step 1
   - `PUBLIC_URL`: the service's URL as Render shows it, e.g. `https://pravas-api.onrender.com`.
     Render adds a suffix such as `-8leg` when the name is taken.
   - `APP_URL`: your Vercel URL (you can set it after step 3)

   `JWT_SECRET` and `SEED_ADMIN_PASSWORD` are generated for you. The first boot creates
   `admin@pravas.example` with that password, which you can read on the service's Environment
   tab. Check `{PUBLIC_URL}/api/health/ready`.
3. **Web app on Vercel.** Import the repository and set **Root Directory** to `frontend`.
   [frontend/vercel.json](frontend/vercel.json) adds the API proxy, security headers and caching.
   Set `VITE_SITE_URL` to your Vercel URL and `VITE_LIVE_ORIGIN` to `wss://` plus your Render
   host. If Render's URL differs from the one in `vercel.json`, update the three `destination`s.
   Pushes to `main` then deploy both services automatically.
4. **Optional extras**, set on Render:
   - *Language model:* `ANTHROPIC_API_KEY`, or a free `GEMINI_API_KEY` / `GROQ_API_KEY`. Without any, Priya runs in rules mode.
   - *Google sign-in:* create a "Web application" OAuth client in Google Cloud Console, add
     `{APP_URL}/api/auth/google/callback` as an authorised redirect URI, and set
     `GOOGLE_CLIENT_ID` and `GOOGLE_CLIENT_SECRET`.
   - *Password-reset email:* a [Resend](https://resend.com) API key, plus `EMAIL_FROM` once you
     have verified a sending domain. Until then, "Forgot password" is hidden in production.
   - *Phone, SMS and WhatsApp:* Twilio credentials. Point the number's voice webhook at
     `POST {PUBLIC_URL}/webhooks/twilio/voice`.
5. **Public demo.** Sign in as the admin and use the switch at the top of the console to add
   one-click demo accounts and sample students. Turn it off before real students sign up: the
   shared accounts are read-only where it matters, but they can see every lead.

Render's free plan sleeps after 15 idle minutes, so the first request after a pause takes about
a minute. A paid instance removes that.

## Tests and quality

```bash
cd backend
pytest                                   # 81 tests: units + API against a real MongoDB test database
python -m evals.retrieval_eval           # recall@5, MRR, answer/refuse rates, rules-mode quote accuracy
python -m evals.extraction_eval          # field precision and recall
ruff check . && ruff format --check .

cd ../frontend
npm run typecheck && npm run lint && npm test && npm run build    # 37 Vitest tests
npm run e2e                              # Playwright journeys against a running, seeded API
```

- Backend tests run against a real MongoDB database named `pravas_test` (`TEST_MONGODB_URI`
  overrides it) and refuse to run against any database whose name lacks "test". Google, Resend
  and Twilio are mocked at the HTTP layer, with signed webhook requests.
- The Playwright suite covers a student's journey from signup to booking, the counsellor console,
  the knowledge queue and session management.
- [CI](.github/workflows/ci.yml) runs lint, tests, both evals, the frontend checks and a Docker
  build on every push.
- On the live site, Lighthouse (mobile) scores 100 for accessibility, best practices and SEO on
  every public page.

## Design decisions

- **Lexical retrieval over embeddings.** The knowledge base is a few hundred curated chunks full of
  names, numbers and Hinglish phrasing. BM25F with synonyms is fast, runs in-process with no
  vector database, is easy to debug, and is measured against a held-out set. The cost is weaker
  handling of paraphrases, listed below.
- **A gate before the model, not just a prompt.** Telling a model "don't make things up" isn't
  a guarantee. Deciding *whether* to answer from retrieval coverage, before any model runs,
  makes refusals testable and lets the system work with no model at all.
- **Rules first, LLM second.** Extraction and scoring are deterministic, so a lead's score never
  depends on which provider happened to answer, and the whole product works without an API key.
- **Scores carry their reasons.** The score is stored with the sentence behind every point, so the
  student's plan and the counsellor's view explain themselves the same way.
- **A proxy instead of cross-site cookies.** Serving the API under the web app's domain avoids
  third-party cookies entirely, at the cost of one hop through Vercel's edge.

## Known limitations

- **Live integrations aren't exercised against real accounts.** Twilio voice, Verify and WhatsApp,
  Sarvam TTS, Google sign-in and Resend email are covered by tests with signed requests and mocked
  HTTP, and turn on when their keys are set.
- **Rules-mode answers are plain.** Without an LLM, Priya quotes the best passage verbatim, and on
  the held-out set it picks the right passage 70% of the time.
- **Retrieval is lexical.** Paraphrases far from the knowledge base's wording can miss.
- **One API instance.** The live feed, rate limiter and TTS cache live in the process. Running
  more instances would need Redis.
- **Rate limits behind the Vercel proxy** see Vercel's edge address, not each visitor's, so per-IP
  limits (signups, reset requests) are shared per edge. Sign-in limits are also per email.
- **Scores are snapshots.** The financial component converts costs at the exchange rate of the
  moment, and a lead is re-scored when the student talks or edits their profile, not when rates
  move.
- **Knowledge base figures** (fees, deadlines, visa costs) come from a 2025–26 collection and need
  periodic review. Exchange rates are live.

## Repository layout

```text
backend/
  app/
    ai/           engine (conversation lifecycle), retrieval (BM25F), nlu, scoring, matching, llm chain, kb loader
    routes/       auth, student, console, catalog, telephony (Twilio webhooks)
    core.py       sessions, tokens, rate limiting, errors
    main.py       app factory, security headers, health, robots.txt and sitemap
  data/kb/        the curated knowledge base
  evals/          retrieval and extraction evals (tuning + held-out)
  scripts/seed.py staff accounts and demo data
  tests/          pytest suite
frontend/
  src/pages/      public site, student app (/app), staff console (/console)
  src/components/ shared UI
  e2e/            Playwright journeys
  vercel.json     API proxy, headers, caching
scraper/          the one-off tool that built the knowledge base JSON (not part of the runtime)
docs/screenshots/ the images in this README
render.yaml       Render blueprint for the API
Dockerfile        API image (also serves the built web app in single-container mode)
```

## License

[MIT](LICENSE)
