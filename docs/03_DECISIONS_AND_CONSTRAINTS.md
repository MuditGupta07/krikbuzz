# 03 — Architectural Decisions (ADRs) & Constraints

## Architectural Decision Records

### ADR-01: Single-Origin Deployment in Singapore (FastAPI Serving Vite `dist/`)
- **Decision:** Build React/Vite into static assets and mount `frontend/dist` inside FastAPI on Render (Singapore region), co-located with Supabase (Singapore region).
- **Why:** Submission accepts one live URL; automated tests hit both `/api/*` and `/ws` on that host. Vercel free-tier rewrites do not proxy WebSockets. Co-locating Render and Supabase in Singapore minimizes DB round-trip latency for the 50-client test.
- **Keep-Alive:** External 10-min ping (`cron-job.org` / UptimeRobot) to `GET /api/health` prevents Render's 15-min spin-down. Keep only 1 free Render web service in the workspace (750 hrs/month cap).

### ADR-02: Supabase PostgreSQL via Session Pooler (IPv4) + 20,000-Ball Window
- **Decision:** Use Supabase strictly as hosted PostgreSQL via its **Session Pooler** connection string (IPv4, port `5432`).
- **Why:** Supabase's direct connection is IPv6-only by default (unreachable from Render). Neon's free tier caps at 100 CU-hours/month (~16.6 days of 24/7 writes), whereas Supabase has no compute-hour cap.
- **Storage Hygiene:** Keep ~20,000 recent balls (~16+ hours of history for `since=0` tests, ~10–15 MB in Postgres). When pruning, delete only **whole finished match cycles** while keeping `seq` strictly increasing. Document this window in `README.md`.

### ADR-03: Non-Blocking `bcrypt` on 0.1 vCPU
- **Decision:** Run `bcrypt` password hashing/verification inside `await asyncio.to_thread(...)` (with `rounds=10`).
- **Why:** Render's free instance provides 0.1 vCPU. Running CPU-bound `bcrypt` on the main event loop during signup/login would stall WebSocket heartbeats and ball fan-out.

### ADR-04: Per-Client Bounded WebSocket Queues + Locked Ball Publisher
- **Decision:** Route all ball creation (simulator + `/simulate`) through one `asyncio.Lock` per match, and give each WebSocket client an `asyncio.Queue(maxsize=50)` with its own sender task. Keep runtime state (`_match_locks`, `WSHub`, `_innings_cache` keyed by `(match_id, cycle, innings)` validated by `last_seq`, `chat_rate_limiter`, `_model_cooldowns`) in-process on a single Render worker (G1 Redis deferred), run `demo` at `DEMO_BALL_INTERVAL_SECONDS = 2.5` (under 3s), cap fresh `since=0`/omitted loads (`150` REST / `100` WS), paginate WS `since > 0` in 500-ball chunks, and remove the default 150-ball cap on REST cursor replay. `_last_match_results` was removed; final-ball broadcasts pass `cycle_override=state.match_cycle`; background AI tasks are spawned inside the match lock without awaiting them.
- **Why:** Prevents `seq` collisions between simulator and admin calls, prevents one slow mobile connection from stalling the other 49 clients (which `asyncio.gather` would do), eliminates silent 200-ball replay gaps, avoids first-load history floods, and keeps free-tier infra zero-cost while accepting documented v1 trade-offs (single-process state, numeric-only commentary guardrail, broadcast-only G2 summary, public demo admin creds, unauth `/ask`).

### ADR-05: Isolated LLM Quotas, Batched Commentary & 429 Circuit Breaker
- **Decision:**
  - **Commentary:** Immediately broadcast a deterministic template on every ball; buffer deliveries per match and upgrade them in-place via **1 batched `gemini-3.1-flash-lite` (`thinkingLevel: "minimal"`, `httpx.Timeout(20.0, connect=5.0)`) JSON call per over/innings**, guarded by the active-listener gate and per-ball numeric verification.
  - **Ask & Innings Summary:** Groq `openai/gpt-oss-120b` (`reasoning_effort: "low"`) primary → `gemini-3.1-flash-lite` fallback, grounded with 1st-innings + chase-target context, `_FIRST_NAMES` matching, and unmatched-subject refusal.
  - **Moderation:** Local EN/Hinglish/Devanagari filter first → Groq `openai/gpt-oss-20b` (`reasoning_effort: "low"`), fail-open on errors.
  - **429 Circuit Breaker & Diagnostics:** Per-model cooldown honoring `Retry-After` (or 5-minute default), logged once per window; failure logs include `{type(exc).__name__}: {exc!r}`.
- **Why:** Cuts per-over commentary quota usage by ~6x, prevents commentary volume from starving Ask/Moderation, guarantees zero hallucinated stats via per-ball numeric verification, and guarantees `422` abuse blocking even at zero LLM quota.

### ADR-06: Prediction Window (`nextOver`) & Bonus Prioritization
- **Decision:** Expose `nextOver` in match state, accept predictions only for that next unstarted over (~18s window), and display the countdown clearly in the UI. Ship **Voice "Ask the Match"** first to lock in the +30 bonus; add **Offline PWA** only after all 100 mandatory points and the 50-client live test pass.

### ADR-07: "Stadium Afterdark" Design System & Frontend Rendering Performance Guardrails
- **Decision:** Adopt the **Stadium Afterdark** palette (`#090D0B` / `#101713` / `#141D18` surfaces, `#26332B` 1px borders, `#B6FF5C` electric green primary accent, `#36D99A` secondary accent, `#FF5C68` danger/wicket) with **Space Grotesk** display headings/scores + **Inter** body (`tabular-nums`), and enforce strict 60fps rendering guardrails:
  - Isolate panel re-renders with `React.memo`, `useCallback`, and `useMemo` (splitting `Leaderboard` from `PredictionsPanel`).
  - Cap rendered DOM lists (`BallFeed`: latest 60 balls with "Show older" toggle; `ChatPanel`: latest 100 messages).
  - Use stable entity keys only (`ball.seq`, `msg.id`).
  - Animate only GPU-composited properties (`transform`, `opacity`, ≤600ms) and honor `prefers-reduced-motion`.
  - Reserve min-heights on the scoreboard, over-timeline pill strip, and commentary slots to keep CLS = 0.
  - Restrict `backdrop-blur` strictly to sticky overlays/modals (never stacked on scrolling cards).
- **Why:** Prevents long-running live tabs and mobile GPUs from stalling under continuous 3-second ball streams, live commentary updates, and active fan chat.

### ADR-08: Grounded Match Analyst, Zero-Cost Client Localization, Web Audio SFX & CI
- **Decision:**
  - Upgrade **Ask the Match** from a 6-intent classifier to a **Grounded Match Analyst** using a rich DB match snapshot (batters, bowlers, over-by-over breakdown, most expensive over, fall of wickets, last 12 balls), routed to **Groq `openai/gpt-oss-120b` (`reasoning_effort: "low"`) → `gemini-3.1-flash-lite` (`thinkingLevel: "minimal"`) fallback**, with batched end-of-over commentary on `gemini-3.1-flash-lite`, moderation on local EN/Hinglish/Devanagari → `openai/gpt-oss-20b`, per-model 429 cooldowns (`Retry-After` or 5 min), and a smart numeric guardrail allowing safe derived sums/differences while rejecting hallucinated stats.
  - Keep WS `"type": "commentary"` in English and render `Hinglish` / `हिंदी` ball commentary **client-side** from structured ball JSON (`utils/localization.ts`) so language switching burns zero extra LLM quota.
  - Synthesize subtle boundary/maximum/wicket cues via the native **Web Audio API** (`utils/stadiumAudio.ts`, muted by default, zero MP3 assets) and enforce live commentary **Play/Pause** (paused by default to respect autoplay policies).
  - Support 3 WCAG-compliant CSS-variable themes (`afterdark`, `light`, `midnight`) toggled via `data-theme` on `<html>`, and automate `pytest` + `tsc/vite build` in `.github/workflows/ci.yml`.
- **Why:** Raises product polish and analyst depth without adding infra costs, audio bloat, or extra LLM quota pressure.

---

## Non-Negotiable Engineering Invariants
1. **Never block the FastAPI event loop:** All DB (`asyncpg`), HTTP (`httpx.AsyncClient`), and CPU-bound (`bcrypt` via `asyncio.to_thread`) work must be non-blocking.
2. **`seq` never resets, collides, or decreases** for a given `match_id`, even across server restarts or `demo` match loops.
3. **LLM never blocks ball delivery:** Ball JSON broadcasts first; commentary arrives asynchronously.
4. **No secrets in Git:** `.env` gitignored; `.env.example` committed with placeholder keys only.