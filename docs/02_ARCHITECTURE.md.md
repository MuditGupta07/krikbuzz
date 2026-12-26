# 02 — System Architecture: Krikbuzz Live

## 1. High-Level Topology (Single-Origin Deployment · Singapore Region)

```text
                        ┌──────────────────────────────────────────────┐
                        │   Client (Mobile Browser / PWA / Test Suite) │
                        │   React + Vite + Tailwind + Web Speech API   │
                        └──────────────┬───────────────┬───────────────┘
                                       │ HTTPS         │ WSS (/ws?matchId&since)
                                       ▼               ▼
┌──────────────────────────────────────────────────────────────────────────────┐
│            Render Web Service (Singapore, Single Origin, FastAPI)            │
│                                                                              │
│  ┌─────────────────┐  ┌──────────────────┐  ┌─────────────────────────────┐  │
│  │ StaticFiles     │  │ REST API Routers │  │ WebSocket Hub (asyncio)     │  │
│  │ (frontend/dist) │  │ Auth (to_thread  │  │ - In-memory ring buffer     │  │
│  │                 │  │ bcrypt), Matches,│  │ - Buffer-during-replay      │  │
│  │                 │  │ Predict, Chat,   │  │ - Per-client bounded Queue  │  │
│  │                 │  │ Ask, Simulate    │  │   (maxsize=50) + sender task│  │
│  └─────────────────┘  └────────┬─────────┘  └──────────────┬──────────────┘  │
│                                │                           │                 │
│  ┌─────────────────────────────┴───────────────────────────┴──────────────┐  │
│  │ Locked Ball Publisher (asyncio.Lock per match)                         │  │
│  │ Simulator (1 ball/3s) + Admin /simulate → assign seq → commit → push   │  │
│  │ Async Workers: AI Commentary (gated), Over-End Scorer, Innings Summary │  │
│  └──────────────┬──────────────────────────────────────────┬──────────────┘  │
└─────────────────┼──────────────────────────────────────────┼─────────────────┘
                  │ asyncpg (Session Pooler IPv4, port 5432) │ httpx.AsyncClient
                  ▼                                          ▼
┌────────────────────────────────────┐     ┌───────────────────────────────────┐
│ Supabase PostgreSQL (Singapore)    │     │ Isolated LLM Services             │
│ users, matches, balls (20k window),│     │ - Commentary: Groq (2s) → Fallback│
│ predictions, chat_messages         │     │ - Ask/Mod: Gemini (8s/2s)→Local   │
└────────────────────────────────────┘     └───────────────────────────────────┘
```

---

## 2. Database Schema (PostgreSQL / Supabase)

```sql
CREATE TABLE users (
    id            UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    email         VARCHAR(255) UNIQUE NOT NULL,
    name          VARCHAR(120) NOT NULL,
    password_hash VARCHAR(255) NOT NULL,
    role          VARCHAR(20) NOT NULL DEFAULT 'fan' CHECK (role IN ('fan', 'admin')),
    created_at    TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE matches (
    id              VARCHAR(64) PRIMARY KEY, -- 'demo' for always-live match
    title           VARCHAR(200) NOT NULL,
    team_a          VARCHAR(80) NOT NULL,
    team_b          VARCHAR(80) NOT NULL,
    status          VARCHAR(20) NOT NULL DEFAULT 'live',
    current_cycle   INT NOT NULL DEFAULT 1,
    current_innings INT NOT NULL DEFAULT 1,
    last_seq        INT NOT NULL DEFAULT 0,
    updated_at      TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE balls (
    id              BIGSERIAL PRIMARY KEY,
    match_id        VARCHAR(64) NOT NULL REFERENCES matches(id) ON DELETE CASCADE,
    seq             INT NOT NULL, -- Strictly monotonically increasing per match, NEVER resets
    match_cycle     INT NOT NULL DEFAULT 1,
    innings         INT NOT NULL,
    over_number     INT NOT NULL, -- 0-indexed (0..19)
    ball_in_over    INT NOT NULL, -- 1..6 for legal balls
    batter          VARCHAR(100) NOT NULL,
    bowler          VARCHAR(100) NOT NULL,
    runs_off_bat    INT NOT NULL DEFAULT 0,
    extras          INT NOT NULL DEFAULT 0,
    extra_type      VARCHAR(20), -- NULL, 'wide', 'noball', 'bye', 'legbye'
    is_legal        BOOLEAN NOT NULL DEFAULT TRUE,
    is_wicket       BOOLEAN NOT NULL DEFAULT FALSE,
    wicket_type     VARCHAR(40),
    total_runs      INT NOT NULL,
    total_wickets   INT NOT NULL,
    legal_balls     INT NOT NULL,
    commentary      TEXT,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (match_id, seq)
);
CREATE INDEX idx_balls_match_seq ON balls (match_id, seq);

CREATE TABLE predictions (
    id            BIGSERIAL PRIMARY KEY,
    match_id      VARCHAR(64) NOT NULL REFERENCES matches(id) ON DELETE CASCADE,
    user_id       UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    match_cycle   INT NOT NULL DEFAULT 1,
    innings       INT NOT NULL,
    over_number   INT NOT NULL,
    bucket        VARCHAR(10) NOT NULL CHECK (bucket IN ('0-5', '6-10', '11+')),
    points        INT, -- NULL until over completes; then 10, 3, or 0
    created_at    TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (match_id, user_id, match_cycle, innings, over_number)
);
CREATE INDEX idx_predictions_leaderboard ON predictions (match_id, user_id);

CREATE TABLE chat_messages (
    id            BIGSERIAL PRIMARY KEY,
    match_id      VARCHAR(64) NOT NULL REFERENCES matches(id) ON DELETE CASCADE,
    user_id       UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    user_name     VARCHAR(120) NOT NULL,
    text          TEXT NOT NULL,
    created_at    TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX idx_chat_match_created ON chat_messages (match_id, created_at DESC);
```

---

## 3. Critical Mechanics (Walkthrough Core)

### A. Single Locked Ball Publisher (Zero `seq` Collisions)
- Both the background `demo` simulator and admin `POST /api/matches/:id/simulate` route through one `publish_ball(match_id, ball_input)` function guarded by a per-match `asyncio.Lock`.
- Sequence: acquire lock → increment `seq` (resumed from DB `matches.last_seq` on startup) → commit ball + updated `last_seq` to Postgres → append to in-memory ring buffer → enqueue to WebSocket hub → release lock.

### B. Per-Client Bounded Queues & Zero-Gap Reconnect Replay (`/ws?matchId=demo&since=N`)
- Each connected WebSocket gets its own `asyncio.Queue(maxsize=50)` and dedicated sender task. Broadcasting uses non-blocking `put_nowait()`. If a slow phone's queue overflows, that client is disconnected cleanly so the other 49 never stall.
- **Replay Handshake:**
  1. Client connects; server registers socket in `buffering = True` mode with a temporary `pending_queue`.
  2. Server fetches missed balls where `seq > N` (from in-memory ring buffer if covered, else Postgres `ORDER BY seq ASC`).
  3. Server sends missed balls sequentially, tracking `last_sent_seq`.
  4. Server drains `pending_queue`, sending only events with `seq > last_sent_seq` (zero duplicates, zero gaps).
  5. Server sets `buffering = False` and starts the live sender loop.

### C. Anti-Hallucination "Ask the Match" (Intent Router + Numeric Guardrail)
- **Step 1 (Intent Classification):** LLM classifies the user's question into a strict structured intent (`top_scorer`, `bowler_stats`, `current_score`, `run_rate`, `wickets`, `over_summary`, `unsupported`) with an **8-second timeout**.
- **Step 2 (Deterministic DB Compute):** Backend queries Postgres and computes the exact answer in Python. If intent is `unsupported`, immediately refuse without calling the LLM again.
- **Step 3 (Numeric Verification):** If the LLM formats the final sentence, a regex guardrail extracts every number in the LLM output and verifies it exists in the computed source JSON. Any invented number triggers an instant fallback to the deterministic template answer.

### D. Non-Blocking AI Commentary & Quota Isolation
- Ball JSON (`"type": "ball"`) broadcasts immediately (<50ms). Commentary runs in `asyncio.create_task()` and broadcasts separately (`"type": "commentary"`).
- **Quota Isolation:** Commentary uses **Groq** (active-listener gated, 2s timeout, deterministic fallback). **Ask** and **Moderation** use **Gemini** so commentary volume can never starve Q&A or abuse blocking.
- **Moderation:** Local English + Hinglish profanity/abuse filter runs *before* the LLM, ensuring obvious abuse always returns `422` even if external LLM quotas are exhausted.

### E. What Breaks First at 100,000 Fans (Walkthrough Prep)
1. **Single-Process RAM & OS File Descriptors (~5k–10k WS limit):** Fix with horizontal stateless WS gateways + Redis Pub/Sub (G1).
2. **Reconnect Thundering Herd:** 50k simultaneous `?since=N` queries exhaust Postgres connections. Fix by serving recent balls from Redis/edge cache.
3. **Chat Fan-Out Storm ($O(N^2)$) & LLM Moderation Limits:** Fix by sharding chat into ~1k-user rooms, slow-mode, and fast local ML/regex moderation before LLM escalation.