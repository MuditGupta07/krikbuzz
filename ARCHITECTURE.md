# Architecture — Krikbuzz Live

## 1. High-Level Topology (Single-Origin Deployment · Singapore)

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
│  │ + Workbox PWA   │  │ bcrypt), Matches,│  │   (last 200 balls)          │  │
│  │                 │  │ Predict, Chat,   │  │ - Buffer-during-replay      │  │
│  │                 │  │ Ask, Simulate    │  │ - Per-client bounded Queue  │  │
│  │                 │  │                  │  │   (maxsize=50) + sender task│  │
│  └─────────────────┘  └────────┬─────────┘  └──────────────┬──────────────┘  │
│                                │                           │                 │
│  ┌─────────────────────────────┴───────────────────────────┴──────────────┐  │
│  │ Locked Ball Publisher (asyncio.Lock per match)                         │  │
│  │ Simulator (2.5s/ball) + Admin /simulate → assign seq → commit → push   │  │
│  │ Async Workers: AI Commentary (gated), Over-End Scorer, Innings Summary │  │
│  └──────────────┬──────────────────────────────────────────┬──────────────┘  │
└─────────────────┼──────────────────────────────────────────┼─────────────────┘
                  │ asyncpg (Session Pooler IPv4, port 5432) │ httpx.AsyncClient
                  ▼                                          ▼
┌────────────────────────────────────┐     ┌───────────────────────────────────┐
│ Supabase PostgreSQL (Singapore)    │     │ Isolated LLM Services             │
│ users, matches, balls (20k window),│     │ - Commentary: gemini-3.1-flash-   │
│ predictions, chat_messages         │     │   lite (1 batched call / over)    │
│                                    │     │ - Ask/Summary: gpt-oss-120b →     │
│                                    │     │   gemini-3.1-flash-lite           │
│                                    │     │ - Mod: Local → gpt-oss-20b        │
└────────────────────────────────────┘     └───────────────────────────────────┘
```

**Why Single Origin?** Automated evaluators hit both `/api/*` and `/ws` on the same host, and free static proxies do not reliably forward WebSockets. Co-locating FastAPI (serving `frontend/dist`) and Supabase PostgreSQL in Singapore keeps DB round-trips low for the 50-client fan-out test and eliminates CORS overhead.

---

## 2. Database Schema & Key Constraints

Implemented in SQLAlchemy 2.0 async ORM (`backend/app/models.py`), supporting both **Supabase PostgreSQL** (`postgresql+asyncpg://`, compact pool `pool_size=5, max_overflow=5`) and an offline **SQLite** fallback (`sqlite+aiosqlite:///./krikbuzz.db`).

| Table | Purpose | Key Constraints & Indexes |
| :--- | :--- | :--- |
| `users` | Accounts (`fan` / `admin`) | `email UNIQUE`, `CHECK (role IN ('fan', 'admin'))`, UUID PK |
| `matches` | Live match state (`demo`) | `id` PK, tracks `current_cycle`, `current_innings`, `last_seq` |
| `balls` | Append-only delivery log | `UNIQUE (match_id, seq)`, `INDEX idx_balls_match_seq (match_id, seq)` |
| `predictions` | Over-run bucket guesses | `CHECK (bucket IN ('0-5', '6-10', '11+'))`, `UNIQUE (match_id, user_id, match_cycle, innings, over_number)`, `INDEX idx_predictions_leaderboard` |
| `chat_messages` | Moderated fan chat history | `INDEX idx_chat_match_created (match_id, created_at)` |

**20,000-Ball Whole-Cycle Pruning:** When `balls` for `demo` exceeds `20,000` rows (~16+ hours of continuous history), the publisher deletes only **whole completed older match cycles** (always keeping the current and previous cycle). `matches.last_seq` and `balls.seq` are **never reset or reused**, even across match loops or server restarts. Balls pruned past the 20,000-ball rolling window are no longer recoverable.

---

## 3. Core Engineering Deep-Dives

### A. Single Locked `publish_ball()` (Zero `seq` Collisions) & `_innings_cache`
Both the background `demo` simulator (`DEMO_BALL_INTERVAL_SECONDS = 2.5`, under 3s) and admin `POST /api/matches/:id/simulate` funnel through one `publish_ball(match_id)` function guarded by a per-match `asyncio.Lock`. Inside the lock:
1. Read current `Match` state and latest `Ball` rows via `_innings_cache` (per-process cache keyed by `(match_id, cycle, innings)` and validated against `match.last_seq`; `_last_match_results` has been removed so match results are derived deterministically from DB state).
2. Run the pure scorecard transition (`engines/scorecard.py`) for runs, wickets, legal balls, wides/no-balls, 20-over / 10-wicket rollover, and Innings-2 target chase completion.
3. Assign `seq = match.last_seq + 1` and flush the ball.
4. If an over or innings just completed, atomically score all unscored predictions (`10` exact / `3` adjacent / `0` miss) inside the same transaction.
5. Prune whole older `demo` cycles if count > 20,000, commit, refresh `_innings_cache`, and build the final-ball scorecard broadcast using `innings_override=state.innings, cycle_override=state.match_cycle` so the closing ball of an innings or match cycle never emits an empty next-innings scorecard.
6. Append to the in-memory ring buffer, broadcast `"type": "ball"` (plus `"type": "scorecard"` and `"type": "leaderboard"` if scored), and create tracked `asyncio.create_task()` background workers for AI commentary and (on innings end) the G2 3-highlight summary — created inside the match lock **without awaiting them there**, so ball delivery and lock release never block on LLMs.

### B. Zero-Gap Reconnect Replay & Per-Client Bounded Queues
Each WebSocket client gets its own `asyncio.Queue(maxsize=50)` and dedicated sender task. Broadcasts use non-blocking `put_nowait()`: if a slow mobile connection fills its 50-message buffer, that client is disconnected cleanly (`code=1008`) so the remaining 49 clients never stall (unlike `asyncio.gather(send_json(...))`).

**Buffer-During-Replay Handshake (`/ws?matchId=<id>&since=<seq>`):**
1. Accept socket and register `WSClient` (`@dataclass(eq=False)` for identity hashing) in `buffering = True` mode with a temporary `pending` deque.
2. Fetch missed balls (`seq > since`) from the 200-ball in-memory ring buffer when covered (`first_seq <= since + 1`), otherwise fall back to PostgreSQL `ORDER BY seq ASC`.
3. Stream missed balls sequentially, tracking `last_sent_seq`.
4. Drain `client.pending`, emitting only ball events with `seq > last_sent_seq` (zero gaps, zero duplicates).
5. Atomically switch `client.buffering = False` (no `await` between empty check and flag flip) and start the live sender loop.

### C. Anti-Hallucination "Ask the Match" (Grounded Match Analyst + Smart Numeric Guardrail)
1. **Rich Deterministic Match Snapshot:** Queries PostgreSQL and builds a complete snapshot (`score`, `overs`, `run_rate`, `extras`, `fours`, `sixes`, full batter & bowler tables with SR/economy/dismissals, `over_by_over` breakdown, `most_expensive_over`, `fall_of_wickets`, `last_12_balls`), plus `first_innings` stats and `chase` context (`target`, `runs_needed`, `balls_remaining`, `required_run_rate`) during Innings 2.
2. **Grounded Analyst LLM Prompt:** Accepts `{ question, language }` (`en`, `hinglish`, `hi`) and calls **Groq `openai/gpt-oss-120b` (`reasoning_effort: "low"`)** primary with **`gemini-3.1-flash-lite` (`thinkingLevel: "minimal"`)** fallback to answer nuanced, comparative, and tactical questions in 2–4 crisp sentences while strictly refusing out-of-scope prompts (weather, biography, past tournaments, trivia), external players, and unmatched subjects. Uses a `_FIRST_NAMES` mapping (e.g., `"rohit"` → `"sharma"`, `"virat"` → `"kohli"`) for natural single-player queries.
3. **Smart Numeric Verification Guardrail:** `verify_numbers_grounded()` extracts every integer/decimal token from the LLM output and checks it against the snapshot plus safe derived stats (boundary totals, last-3-over sums, top-2 deltas). Any hallucinated number falls back cleanly to a localized deterministic analyst answer.

### D. Quota Isolation, Batched Commentary & 429 Circuit Breaker
- **Commentary (Batched per Over):** Immediately broadcasts a deterministic broadcast template on every ball (never blocks delivery), buffers balls per match, and upgrades them in-place at over/innings end via **1 batched `gemini-3.1-flash-lite` (`thinkingLevel: "minimal"`, `httpx.Timeout(20.0, connect=5.0)`) JSON call** (`{ "<seq>": "<line>" }`), guarded by the active-listener gate (`ws_hub.active_client_count(match_id) > 0` or admin `/simulate`) and per-ball numeric verification (`verify_numbers_grounded()`). Malformed JSON logs a warning and keeps templates intact.
- **Ask & Innings Summary:** Primary **Groq `openai/gpt-oss-120b` (`reasoning_effort: "low"`)** → **`gemini-3.1-flash-lite`** fallback (interactive Ask and Moderation timeouts remain tighter than the 20s background batch timeout), with whole-word out-of-scope regexes, external-player / unmatched-subject refusal, and single-player deterministic fallbacks.
- **Moderation:** Local word-boundary + obfuscation-normalized **EN / Hinglish / Devanagari** profanity filter first (allowing benign names/words like `"Shitij"`, `"lauded"`, `"MC Dhoni"` while blocking spaced/obfuscated slurs), followed by **Groq `openai/gpt-oss-20b` (`reasoning_effort: "low"`)** fail-open check.
- **429 Circuit Breaker & Exception Logging:** Per-model cooldown honors the `Retry-After` response header (or defaults to **5 minutes**), logging **once** per cooldown window and skipping HTTP calls only for the affected model so other models keep serving. LLM failure warning logs format exceptions with `{type(exc).__name__}: {exc!r}` so empty-message `httpx`/`asyncio` errors remain diagnosable in Render logs.
- **Full Scorecard & Live Crease Bar:** `compute_crease_state()` deterministically reconstructs `striker`, `non_striker`, `yet_to_bat`, and dismissed batters from persisted deliveries (swapping strike on odd physical runs and over ends). Innings 2 ends immediately when `runs > target`, computing `match_result`. Exposed via `GET /api/matches/:id`, `GET /api/matches/:id/scorecard`, and live `"type": "scorecard"` WS events.
- **Replay & Production Guard:** Fresh loads (`since=0` or omitted) cap at the latest **100** balls over WS and **150** balls over REST to prevent history floods. Cursor replay (`since > 0`) paginates in chunks of **500** in WS (`_fetch_missed_balls_from_db`, eliminating any silent 200-ball gap) and removes the default 150-ball cap on REST (`limit` defaults to `None`). Production startups (`RENDER=true` or `ENV=production`) refuse to boot with the default placeholder `JWT_SECRET`.
- **Client-Side Multi-Language & Audio:** WS `"type": "commentary"` stays English-only; `Hinglish` and `हिंदी` ball commentary are synthesized client-side from structured ball JSON (`utils/localization.ts`, zero extra LLM quota). Play/Pause Live Commentary (`speechSynthesis`, cancelling stale queued speech) and Web Audio API Stadium SFX (`4`/`6`/`W`, muted by default, zero MP3 assets) run entirely in the browser.

### E. Non-Blocking Compute on 0.1 vCPU & 60fps Frontend Guardrails
- **Backend:** Password hashing/verification (`bcrypt`, `rounds=10`) runs inside `await asyncio.to_thread(...)` so login/signup bursts never stall WebSocket heartbeats or ball fan-out.
- **Frontend (3-Theme System + CI):** `data-theme` CSS custom properties drive **Stadium Afterdark**, **Broadcast Light**, and **Midnight Gold** with zero re-render cost. `React.memo` wraps every panel (`Scoreboard`, `BallFeed`, `PredictionsPanel`, `Leaderboard`, `ChatPanel`, `AskPanel`), DOM lists are capped (`60` visible balls, `100` chat messages) with stable keys (`ball.seq`, `msg.id`), animations use only GPU-composited `transform`/`opacity` (≤600ms, honoring `prefers-reduced-motion`), min-heights keep `CLS = 0`, and `backdrop-blur` is restricted to sticky overlays/modals (never stacked on scrolling cards). GitHub Actions CI (`.github/workflows/ci.yml`) runs parallel `backend-tests` (`pytest`) and `frontend-build` (`tsc + vite`) jobs on every push/PR to `main`.

---

## 4. Key Trade-Offs, Known v1 Limitations & "What Breaks First at 100,000 Fans"

| Decision | Benefit | Trade-Off |
| :--- | :--- | :--- |
| In-process `WSHub`, `_match_locks`, `_innings_cache`, `chat_rate_limiter`, `_model_cooldowns` | Zero extra infra cost, `<50ms` fan-out at 50 clients | Per-process state (single-instance Render); scaling horizontally requires Redis Pub/Sub (G1 deferred) + distributed lock/state |
| Supabase Session Pooler (IPv4) | Avoids IPv6-only direct connection issues and Neon CU-hour caps | Fixed connection pool (`pool_size=5, max_overflow=5`) requires short transactions |
| 20,000-ball rolling window | Keeps free-tier DB storage compact (~10–15 MB) | Balls pruned past the rolling window are no longer recoverable |

**Known v1 Trade-Offs:**
- **Per-process runtime state:** Match lock, WS hub, `_innings_cache`, rate limiter, over commentary buffer, and 429 cooldown map live in-memory in a single Render worker (G1 Redis deferred).
- **Numeric-only commentary guardrail:** `verify_numbers_grounded()` validates cited numbers per ball, not subjective narrative phrasing or player sentiment.
- **Broadcast-only G2 innings summary:** `"type": "innings_summary"` is pushed live over WebSocket and not persisted to its own DB table for late joiners.
- **Public demo admin credentials:** Seeded `admin@krikbuzz.live` / `Admin@1234` credentials are exposed for evaluation convenience (`JWT_SECRET` guard blocks default secrets in production).
- **Unauthenticated `/ask`:** `POST /api/matches/:id/ask` has no auth or rate limit in v1 so anonymous evaluators and incognito visitors can query immediately.

**What breaks first at 100,000 concurrent fans:**
1. **Single-Process RAM & OS File Descriptors (~5k–10k WS ceiling):** Fix by running stateless horizontal WebSocket gateway replicas behind a load balancer connected via **Redis Pub/Sub**.
2. **Reconnect Thundering Herd:** 50k phones reconnecting simultaneously with `?since=N` would saturate PostgreSQL connections. Fix by serving recent ball ranges from Redis / edge cache with read replicas.
3. **Chat Fan-Out Storm ($O(N^2)$) & Moderation Cost:** Broadcasting every chat message to 100k sockets melts bandwidth and LLM quotas. Fix by sharding chat into ~1k-user rooms, enforcing slow-mode, and relying on fast local ML/regex moderation before LLM escalation.
