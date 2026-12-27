# Krikbuzz Live

A real-time, mobile-first cricket match centre built for the **AccioJob India AI Open 2026 — Round 2 (Full Stack Developer · Build Level)**, deployed on a **single origin** (FastAPI serving the built React + Vite frontend and WebSocket hub).

- **Live URL:** https://krikbuzz-l9yy.onrender.com/
- **API Health Check:** https://krikbuzz-l9yy.onrender.com/api/health
- **Interactive API Docs:** https://krikbuzz-l9yy.onrender.com/docs

---

## What It Is

Krikbuzz Live streams an always-live simulated T20 match (`demo`: IND vs AUS, emitting 1 delivery every **2.5 seconds** forever across match cycles) with zero-gap WebSocket reconnect replay, exact ball-by-ball scorekeeping, over-run predictions with a live podium leaderboard, rate-limited & moderated fan chat with quick cricket reactions, async AI commentary, grounded "Ask the Match" Q&A (with Voice input), and an offline-capable PWA scorecard.

The UI ships with 3 WCAG-compliant CSS-variable themes (**Stadium Afterdark**, **Broadcast Light**, **Midnight Gold**), **EN / Hinglish / हिंदी** localization, **Play/Pause Live Commentary** audio, **one-tap Shareable Score Card**, and subtle **Web Audio API Stadium SFX** — all backed by `React.memo` render isolation, capped DOM lists, and GPU-composited animations.

---

## Seeded Test Logins

| Role | Email | Password | Capabilities |
| :--- | :--- | :--- | :--- |
| **Fan** | `fan@krikbuzz.live` | `Fan@1234` | Predict overs, rank on leaderboard, post moderated chat |
| **Admin** | `admin@krikbuzz.live` | `Admin@1234` | All fan features + `POST /api/matches/demo/simulate` ("Simulate Ball") |

*(Quick-fill buttons for both accounts are available inside the Login modal.)*

---

## Feature Status Checklist

| ID | Feature | Status | Notes |
| :--- | :--- | :--- | :--- |
| **M1** | Auth & Roles (JWT + `bcrypt`) | ✅ Complete | `asyncio.to_thread` bcrypt (rounds=10); server-side `fan`/`admin` RBAC |
| **M2** | Live Feed & Data Model | ✅ Complete | Locked `publish_ball()`, monotonic `seq`, deterministic crease tracking, Innings-2 target chase, **Live Crease Bar & Full Scorecard Modal** |
| **M3** | Realtime WebSocket & Replay | ✅ Complete | 50-client fan-out **`0.204s`** live; `since=0`/omitted capped (`100` WS / `150` REST), `since > 0` paginated (`500`/page WS, uncapped default REST cursor), per-client bounded queue (`maxsize=50`) |
| **M4** | Over Predictions & Leaderboard | ✅ Complete | `0-5`, `6-10`, `11+`, `nextOver` locking, DB unique constraint, 10/3/0 auto-scoring, podium leaderboard |
| **M5** | Moderated Fan Chat | ✅ Complete | Sliding window (`5 msgs / 10s` → `429`), local EN/Hinglish/Devanagari filter → Groq `openai/gpt-oss-20b` (`reasoning_effort: "low"`) → `422`, quick reactions |
| **M6** | Grounded AI (Commentary & Ask) | ✅ Complete | Batched end-of-over `gemini-3.1-flash-lite` (`thinkingLevel: "minimal"`, `20s` bg timeout) over immediate templates; Ask/Summary via Groq `openai/gpt-oss-120b` → `gemini-3.1-flash-lite` w/ 1st-innings + chase grounding, `_FIRST_NAMES`, per-model 429 cooldown |
| **M7** | Product Quality & Engineering | ✅ Complete | 3 themes, EN/Hinglish/हिंदी, Play/Pause audio, Share Score card, Web Audio SFX, ARIA/keyboard nav, GitHub Actions CI, **31 passed** tests |
| **G2** | AI Innings Summary | ✅ Complete | Async 3-highlight banner broadcast via WS (`"type": "innings_summary"`) on innings end |
| **B1** | Voice "Ask the Match" (Bonus) | ✅ Complete | Web Speech API (`SpeechRecognition`) mic input + optional `speechSynthesis` read-aloud toggle |
| **B2** | PWA Offline Scorecard (Bonus) | ✅ Complete | `vite-plugin-pwa` manifest + Workbox caching + `localStorage` scorecard cache with `?since=<seq>` catch-up |

> **Storage Hygiene Note (20,000-Ball Window):** For the always-live `demo` match, Krikbuzz retains approximately the latest **20,000 deliveries** (~16+ hours of continuous history). Pruning deletes only **whole completed older match cycles**, ensuring `seq` remains strictly monotonically increasing across loops and restarts; balls pruned past this window are no longer recoverable.

---

## API Contract

| Method / Proto | Path | Auth | Behavior |
| :--- | :--- | :--- | :--- |
| `GET` | `/api/health` | Public | `200 { "status": "ok" }` |
| `POST` | `/api/auth/signup` | Public | Creates `"fan"` user, returns `{ token, user }` |
| `POST` | `/api/auth/login` | Public | Returns `{ token, user }` |
| `GET` | `/api/matches` | Public | Lists matches including `demo` with full `scorecard` & `nextOver` |
| `GET` | `/api/matches/:id` | Public | Single match detail with full live `scorecard` |
| `GET` | `/api/matches/:id/scorecard` | Public | Full batting/bowling tables, `striker`, `non_striker`, `yet_to_bat`, `target`, `runs_needed`, `required_run_rate`, `match_result` |
| `GET` | `/api/matches/:id/balls?since=<seq>&limit=<n>` | Public | `{ "balls": [...] }` (latest `150` default when `since=0`; strictly `seq > since` ASC with no default cap when `since > 0`) |
| `WS` | `/ws?matchId=<id>&since=<seq>` | Public | Zero-gap replay + live `ball`, `commentary`, `chat`, `leaderboard`, `innings_summary` |
| `POST` | `/api/matches/:id/predictions` | Bearer | `{ innings, over, bucket }`; rejects started/duplicate overs |
| `GET` | `/api/matches/:id/leaderboard` | Public | Ranked users with points & exact picks |
| `GET` | `/api/matches/:id/chat` | Public | Last 50 chat messages |
| `POST` | `/api/matches/:id/chat` | Bearer | `{ text }`; `429` above 5/10s, `422` if abusive |
| `POST` | `/api/matches/:id/ask` | Public | `{ question, language? }` (`en`\|`hinglish`\|`hi`) → `{ answer }` grounded in rich match snapshot |
| `POST` | `/api/matches/:id/simulate` | Admin | Publishes a ball through the locked publisher (`403` for `fan`, `401` unauth) |

---

## Local Setup

### 1. Environment Variables
Copy [.env.example](.env.example) to `.env` in the repo root:

```powershell
Copy-Item .env.example .env
```

Leave `DATABASE_URL` empty for instant offline local development (falls back automatically to `sqlite+aiosqlite:///./krikbuzz.db`), or set your Supabase PostgreSQL **Session Pooler (IPv4, port 5432)** URL (`postgresql+asyncpg://...`). LLM keys (`GROQ_API_KEY`, `GEMINI_API_KEY`) are optional locally—deterministic fallbacks keep every feature working offline.

### 2. Backend (FastAPI)
```powershell
cd backend
python -m pip install -r requirements.txt
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

If `frontend/dist` is built, FastAPI serves both the UI and API/WS on `http://127.0.0.1:8000`.

### 3. Frontend (React + Vite + Tailwind)
```powershell
cd frontend
npm install
npm run build   # Builds frontend/dist for single-origin serving
npm run dev     # Optional hot-reload dev server (proxies /api and /ws to :8000)
```

- **Keep-Alive:** 10-minute external cron ping to `GET /api/health` is configured to keep the Render instance warm.

### 4. Automated Verification
```powershell
# Unit + REST/WS contract + local 50-client fan-out tests (31 passed)
cd backend
python -m pytest -v

# Live deployment verification against Render (REST + RBAC + 50-client WSS + replay + Ask)
python tests/test_live_deploy.py https://krikbuzz-l9yy.onrender.com
```

**Latest Verified Live Deployment Run (`test_live_deploy.py`):**
- 50-concurrent-client WSS fan-out delivered in **`0.204s`** (`< 1s` requirement).
- `GET /api/matches/demo/balls?since=0` capped cleanly at **`150` balls**.
- Zero-gap ordered WSS reconnect replay verified.
- Admin simulate RBAC verified (`403` fan / `200` admin).

---

## AI Usage Log

- **Tools Used:** Gemini (architecture, planning, edge-case review), Claude (architecture stress-testing & review), Cursor / Claude Code (implementation & test scaffolding).
- **Human Verification:** All API contracts, SQL constraints, WebSocket replay ordering, numeric guardrails, and 50-client live load tests verified via `pytest` and manual testing.

---

## Further Documentation
- [ARCHITECTURE.md](ARCHITECTURE.md) — System diagram, database schema, critical mechanics, trade-offs, and 100k-fan scaling analysis.
