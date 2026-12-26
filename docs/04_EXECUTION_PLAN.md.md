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
- [ ] Build complete mobile-first React + Tailwind UI:
  - Live Scoreboard + Ball-by-Ball Feed + Commentary
  - Predictions Card (with `nextOver` ~18s countdown) + Live Leaderboard
  - Live Fan Chat (with rate-limit & `422` moderation feedback)
  - "Ask the Match" panel
  - Auth modal (Signup/Login) + Loading, Empty, Error states + ARIA/keyboard nav.
- [ ] **Commit & deploy to Render.**

### Slice 4 — Bonus, Final Verification & Docs (Sun Dec 27, Afternoon–Evening: ~5 hrs)
- [ ] Implement **B1: Voice "Ask the Match"** (Web Speech API mic button + live transcript).
- [ ] *(Optional — only if all 100 mandatory pts + 50-client live test are green)* Implement **B2: PWA Offline Scorecard** (`vite-plugin-pwa` + `localStorage` cache).
- [ ] Run full `pytest` unit + contract + 50-client WS suite against **live Render URL**.
- [ ] Test live URL in **Incognito Window** (desktop + mobile DevTools).
- [ ] Finalize `README.md`, `ARCHITECTURE.md`, and 3-line submission summary.
- [ ] **Submit on AccioJob portal well before 11:59 PM IST.**