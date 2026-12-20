# Fateh AI frontend

React 19 + TypeScript + Vite + Tailwind v4. It talks to the FastAPI backend through relative `/api` URLs using cookie sessions. In development, Vite proxies `/api` (including the `/api/console/live` WebSocket), `/webhooks` and `/tts` to `http://127.0.0.1:8000`.

## Run

```bash
npm install
npm run dev        # http://localhost:5173 (start the backend on :8000 first)
```

| Script | What it does |
|---|---|
| `npm run dev` | Vite dev server with the API proxy |
| `npm run build` | Type-check, then a production build into `dist/` |
| `npm run preview` | Serve the production build |
| `npm run lint` | ESLint (TypeScript + react-hooks) |
| `npm run typecheck` | `tsc --noEmit` |
| `npm test` | Vitest unit tests (jsdom) |
| `npm run e2e` | Playwright journeys in `e2e/` |

### End-to-end tests

The e2e tests run against the real backend, with no mocks. Before you run them:

1. Start the backend on port 8000.
2. Seed the demo data with `python -m scripts.seed --demo`.
3. Start the dev server, or let Playwright start it on port 5173.

The counsellor account defaults to the seeded demo one. Override it with `E2E_COUNSELLOR_EMAIL` and `E2E_COUNSELLOR_PASSWORD`. Each run creates three student accounts and one knowledge gap, then removes the knowledge entry it adds, so runs can be repeated. The backend limits signups to 10 per 5 minutes per IP, so wait about five minutes between back-to-back full runs.

## Layout

```
src/
  lib/          api client (typed, error envelope → ApiError), types, auth context,
                validation, formatting, leads URL query, Web Speech helpers
  components/   ui primitives (Button, Field, Dialog, Segmented…), layouts,
                domain pieces (TurnBubble, BriefView, ScoreBreakdown…), SlotPicker, Toast
  pages/public  Landing, Universities (+detail), Scholarships, Costs, Login, Signup, 404
  pages/app     Dashboard, Chat, Profile, Sessions, History      (students)
  pages/console Overview, Leads (+detail), Live, Conversations, Knowledge,
                Appointments, Analytics, Messages, Team           (counsellor/admin)
e2e/            Playwright journeys
```

## Design notes

- **Palette:** ink navy (`#14213a`), paper cream (`#f5f0e6`), brass accent (`#a87b2f`), with moss and brick for status. The tokens live in `src/styles.css` under `@theme`.
- **Type:** Cormorant Garamond for display, DM Sans for text. Both are self-hosted through Fontsource.
- **Motion:** the only motion is the landing-page hero, and it turns off under `prefers-reduced-motion`.
- **Copy for students:** their lead score is shown as "Readiness". The Hot/Warm/Cold labels appear only in the console.
