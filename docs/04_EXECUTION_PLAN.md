# 04 — Execution Plan (~51 Hours Remaining)

**Current Start:** Fri, Dec 25, 2026 · 9:05 PM IST
**Hard Deadline:** Sun, Dec 27, 2026 · 11:59 PM IST

---

## Repository Structure
```text
krikbuzz-live/
├── docs/                      # Context files (01..05)
├── backend/
│   ├── app/
│   │   ├── main.py            # FastAPI app, lifespan (simulator + seed), static mount
│   │   ├── config.py          # Pydantic settings (.env)
│   │   ├── db.py              # Async SQLAlchemy engine (Supabase Session Pooler)
│   │   ├── models.py          # ORM models (User, Match, Ball, Prediction, Chat)
│   │   ├── schemas.py         # Exact Pydantic request/response contracts
│   │   ├── auth.py            # JWT + asyncio.to_thread(bcrypt) + require_role
│   │   ├── engines/
│   │   │   ├── scorecard.py   # Pure cricket math + nextOver (TDD)
│   │   │   ├── predictions.py # Locking & 10/3/0 scoring (TDD)
│   │   │   ├── rate_limit.py  # 5 msgs / 10s sliding window (TDD)
│   │   │   ├── moderation.py  # Local English + Hinglish filter + LLM check
│   │   │   ├── ws_hub.py      # Ring buffer, replay handshake, per-client queues (TDD)
│   │   │   ├── simulator.py   # Locked publish_ball + demo loop (1 ball / 3s, 20k prune)
│   │   │   └── ai_service.py  # Isolated Groq (commentary) + Gemini (Ask intent + mod)
│   │   └── routers/
│   │       ├── auth.py
│   │       ├── matches.py
│   │       ├── predictions.py
│   │       ├── chat.py
│   │       ├── ask.py
│   │       └── ws.py
│   ├── tests/
│   │   ├── test_engines.py    # Unit tests (TDD)
│   │   └── test_contract.py   # REST + 50-client WS load & replay test
│   └── requirements.txt
├── frontend/
│   ├── src/
│   │   ├── api/               # REST & WebSocket client with auto-reconnect + since=seq
│   │   ├── components/        # Scoreboard, BallFeed, Predictions, Leaderboard, Chat, AskMatch
│   │   ├── hooks/             # useMatchStream, useVoiceAsk, useOfflineCache
│   │   └── App.tsx
│   ├── vite.config.ts
│   └── package.json
├── .env.example
├── README.md
└── ARCHITECTURE.md
```

---

## Vertical Slices Schedule (Optimized Build Order)

### Slice 1 — Auth, Ball APIs, WebSocket Replay & Early Live Deploy (Fri Dec 25, Night: ~4.5 hrs)
- [ ] Init public GitHub repo, push `docs/`, `.gitignore`, `.env.example`.
- [ ] Create Supabase project (**Singapore**) + grab **Session Pooler** (IPv4) URL.
- [ ] Implement `db.py`, `models.py`, `auth.py` (JWT + `asyncio.to_thread` bcrypt + `fan`/`admin` roles), and seed demo users.
- [ ] TDD + code for `scorecard.py` (legal balls, overs, RR, `nextOver`).
- [ ] Implement locked `publish_ball()` + `simulator.py` (resume `last_seq`, 1 ball/3s, 20k whole-cycle prune) + `GET /api/matches`, `GET /api/matches/:id/balls?since=`, admin `POST /api/matches/:id/simulate`.
- [ ] TDD + code for `ws_hub.py` (per-client bounded queue, replay handshake) + `/ws?matchId=&since=`.
- [ ] Scaffold minimal Vite+React shell, mount `dist/` in FastAPI, **deploy to Render (Singapore) + set up 10-min `/api/health` ping**.
- [ ] **Commit & run 50-client WS load + reconnect replay test against the live Singapore URL.**

### Slice 2 — Predictions & Moderated Fan Chat (Sat Dec 26, Morning–Afternoon: ~5 hrs)
- [ ] TDD + code for `predictions.py` (`nextOver` locking, DB unique constraint, 10/3/0 auto-scoring on over end) + `POST /predictions` + `GET /leaderboard`.
- [ ] TDD + code for `rate_limit.py` (5 msgs / 10s → `429`).
- [ ] Build `moderation.py` (local English + Hinglish abuse filter → Gemini check → `422`) + `POST /chat` + WS chat broadcast.
- [ ] **Commit, deploy to Render, and run `test_contract.py` against live URL.**

### Slice 3 — Grounded AI ("Ask" & Commentary) + Mobile-First UI (Sat Dec 26, Evening – Sun Dec 27, Morning: ~8 hrs)
- [ ] Build `ai_service.py`:
  - **Ask the Match** (Gemini, 8s timeout): Intent router → deterministic DB stats compute → numeric regex guardrail → refusal for unsupported questions.
  - **Ball Commentary** (Groq, 2s timeout, active-listener gated, deterministic fallback): async `"type": "commentary"`.
  - **G2 Innings Summary:** async 3-highlight summary on innings end.
- [x] Build complete mobile-first React + Tailwind UI:
  - Live Scoreboard + Ball-by-Ball Feed + Commentary
  - Predictions Card (with `nextOver` ~18s countdown) + Live Leaderboard
  - Live Fan Chat (with rate-limit & `422` moderation feedback)
  - "Ask the Match" panel
  - Auth modal (Signup/Login) + Loading, Empty, Error states + ARIA/keyboard nav.
- [ ] **Commit & deploy to Render.**

### Slice 3.5 — "Stadium Afterdark" Redesign, Reactions & Perf Guardrails (Sat Dec 26, Night)
- [x] Fix demo login credentials across `backend/app/config.py`, `.env.example`, and `AuthModal.tsx` (`fan@krikbuzz.live` / `Fan@1234`, `admin@krikbuzz.live` / `Admin@1234`).
- [x] Apply **Stadium Afterdark** tokens, Space Grotesk + Inter (`display=swap`, `tabular-nums`), ambient radial glow, and `prefers-reduced-motion`.
- [x] Enforce 60fps perf guardrails: `React.memo` isolation (split `Leaderboard`), `useCallback`/`useMemo`, 60-ball & 100-chat DOM caps, stable keys, GPU-only ≤600ms animations, zero stacked blur, reserved min-heights (CLS = 0).
- [x] Upgrade layout: 3-column desktop match centre + mobile sticky scoreboard and 5-tab fixed bottom nav (`Match`, `Predict`, `Ranks`, `Chat`, `Ask AI`).
- [x] Add Over Timeline pills, Top-3 Podium Leaderboard, and quick cricket-reaction chips in Fan Chat.

### Slice 4 — Bonus, Final Verification & Docs (Sun Dec 27, Afternoon–Evening: ~5 hrs)
- [x] Implement **B1: Voice "Ask the Match"** (Web Speech API mic button + live transcript).
- [x] Implement **B2: PWA Offline Scorecard** (`vite-plugin-pwa` manifest + Workbox static caching + `localStorage` scorecard cache with offline banner & auto `?since=<seq>` catch-up).
- [x] Create live-deployment verification script (`backend/tests/test_live_deploy.py`) for Render (`https://krikbuzz-l9yy.onrender.com`).
- [x] Run `python backend/tests/test_live_deploy.py https://krikbuzz-l9yy.onrender.com` against the live Render URL (50-client WSS fan-out `0.204s`, `since=0` capped at `150` balls, zero-gap reconnect replay, RBAC `403/200`).
- [x] Finalize `README.md` and `ARCHITECTURE.md`.
- [ ] **Submit on AccioJob portal well before 11:59 PM IST.**

### Slice 4.5 — Grounded Analyst, Themes, Multi-Language, Audio & CI (Sun Dec 27, Afternoon)
- [x] Upgrade `ai_service.py` to active models (`openai/gpt-oss-20b` / `openai/gpt-oss-120b` + `gemini-3.1-flash-lite`), varied broadcast fallback templates, rich DB snapshot, Grounded Analyst prompt (`en` / `hinglish` / `hi`), and smart numeric guardrail.
- [x] Add `EN | Hinglish | हिंदी` selector (zero-cost client-side ball commentary localization + Ask/Voice language switching) and Play/Pause Live Commentary audio (paused by default).
- [x] Add 3-theme CSS-variable switcher (**Stadium Afterdark**, **Broadcast Light**, **Midnight Gold**).
- [x] Add one-tap **Share Score** card (`navigator.share` + clipboard fallback + 2s toast).
- [x] Add zero-asset Web Audio API stadium SFX (`4` / `6` / `W`, muted by default) and GitHub Actions CI (`.github/workflows/ci.yml`).
- [x] Sync `README.md`, `ARCHITECTURE.md`, and docs context files.