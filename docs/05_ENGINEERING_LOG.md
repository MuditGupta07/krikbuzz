# 05 — Engineering Log, Bugs & AI Usage Tracker

> Keep this updated after every slice. Log only real bugs encountered during implementation here—architectural choices belong in `03_DECISIONS_AND_CONSTRAINTS.md`.

## Sprint Status
- [x] Slice 1: Auth, Ball APIs, WebSocket Replay & Early Live Deploy (Singapore)
- [x] Slice 2: Predictions (`nextOver`), Leaderboard & Moderated Fan Chat
- [x] Slice 3: Grounded AI (Intent-Routed Ask, Gated Commentary) & Mobile UI
- [x] Slice 3.5: Stadium Afterdark Redesign, Quick Reactions & 60fps Perf Guardrails
- [x] Slice 4: Bonus (Voice Ask + B2 PWA), Live Verification Script & Submission Docs
- [x] Slice 4.5: Grounded Analyst AI, 3 Themes, Multi-Language, Stadium Audio, Share Card & CI
- [x] Slice 5: Production Hardening, Capped Replay, Live Crease Bar & Full Scorecard Modal

---

## Real Bugs Encountered & Fixes (Walkthrough Goldmine)
| Date | Area | What Broke | Root Cause | Fix & Verification |
| :--- | :--- | :--- | :--- | :--- |
| 2026-12-26 | `ws_hub.py` (`WSClient`) | `TypeError: unhashable type: 'WSClient'` when adding a WebSocket client to `self._clients[match_id]` set | `@dataclass` with mutable fields (`deque`, `asyncio.Queue`) generates `__eq__` and sets `__hash__ = None` | Added `@dataclass(eq=False)` on `WSClient` for identity-based hashing; verified via WS replay and 50-client fan-out tests |
| 2026-12-26 | `test_slice1_contract.py` (Windows SQLite teardown) | `PermissionError: [WinError 32]` during `TemporaryDirectory` cleanup after fixture teardown | On Windows, `aiosqlite` can briefly keep a file handle open on the temp DB file after `engine.dispose()` | Used `tempfile.TemporaryDirectory(ignore_cleanup_errors=True)` in the test fixture; teardown passes cleanly |
| 2026-12-26 | `config.py` (`JWT_SECRET`) | PyJWT `InsecureKeyLengthWarning` (HMAC key below 32 bytes for HS256) | Default `JWT_SECRET` (`"dev-secret-change-in-production"`) was 31 bytes | Updated default `JWT_SECRET` to >=32 bytes (`"dev-secret-change-in-production-min-32-bytes"`); zero warnings on `pytest` |
| 2026-12-26 | `simulator.py` / `ai_service.py` (`session_factory`) | Contract tests saw `0` balls after `/simulate` and `201` on locked prediction | Default param `session_factory=async_session_factory` bound at function definition time before test fixtures swapped `db.async_session_factory` | Changed defaults to `session_factory=None` and resolved `db_mod.async_session_factory` at call time; all REST/WS DB reads and writes share the active factory |
| 2026-12-26 | `test_slice2_contract.py` (background demo loop) | `over=0` returned `409` on initial prediction and Ask test saw 5 balls instead of 4 | `run_demo_simulator` emits ball #1 immediately on lifespan startup before sleeping | Patched `main_mod.run_demo_simulator` inside `slice2_server` fixture to wait on `stop_event`; production startup stays immediately live |
| 2026-12-26 | `routers/chat.py`, `routers/auth.py` | Starlette deprecation warning on `HTTP_422_UNPROCESSABLE_ENTITY` | Starlette 1.11+ deprecates the old constant name | Switched to `HTTP_422_UNPROCESSABLE_CONTENT`; zero warnings on `pytest` |
| 2026-12-26 | `config.py`, `.env.example`, `AuthModal.tsx` | Demo login hint mismatch (`FanPass123!` / `AdminPass123!` vs `Fan@1234` / `Admin@1234`) | Initial Slice 1 defaults didn't match the updated demo credential convention | Aligned defaults and added quick-fill Fan & Admin buttons in `AuthModal.tsx` (note: delete stale local `krikbuzz.db` to re-seed updated hashes) |
| 2026-12-27 | `ai_service.py`, `moderation.py` | Historical: retired Groq model ID (`llama-3.1-8b-instant`, replaced) | Free-tier model deprecation risk on live commentary/fallback calls | Replaced with active `openai/gpt-oss-20b` / `openai/gpt-oss-120b` and `gemini-3.1-flash-lite` with varied deterministic templates |
| 2026-12-27 | `ws.py`, `matches.py`, `useMatchStream.ts` | First-load history flood when `since=0`/omitted on large DBs | Replayed entire `balls` table from seq 1 | Capped WS `since<=0` replay to last 100 balls and REST `/balls?since=0` to latest 150 balls (ASC); frontend jumps straight to latest window |
| 2026-12-27 | `ai_service.py`, `moderation.py` | Groq `gpt-oss` empty outputs, `"average"` blocked by `"age"`, benign names flagged (`"Shitij"`, `"lauded"`, `"MC Dhoni"`) | Hidden reasoning tokens exhausted `max_tokens`; substring keyword checks & greedy `\w*` regexes | Added `reasoning_effort="low"` + higher `max_completion_tokens` + warning logs; whole-word regexes, external-player refusal, single-player fallback; tightened moderation + spaced/Devanagari slurs |
| 2026-12-27 | `scorecard.py`, `simulator.py`, `main.py` | Dismissed batters could face again, Innings 2 didn't stop on target chase, default `JWT_SECRET` in prod | Round-robin batter picker, no target check, no startup guard | Deterministic `CreaseState` tracking (strike swap on odd runs & over end), Innings-2 target chase result, `FullScorecard` API + Live Crease Bar + Modal, and production `JWT_SECRET` startup guard |
| 2026-12-27 | `ai_service.py`, `moderation.py` | Per-ball LLM commentary burned free-tier quota and lacked 429 isolation | Separate per-ball calls with no per-model cooldown circuit breaker | Removed retired Gemini models; batched commentary to 1 `gemini-3.1-flash-lite` (`thinkingLevel: "minimal"`) JSON call per over/innings over immediate templates; routed Ask/Summary to `openai/gpt-oss-120b` → `gemini-3.1-flash-lite` & Mod to local → `openai/gpt-oss-20b`; added per-model 429 cooldown (`Retry-After` or 5 min, logged once). **28 passed** in `pytest` |
| 2026-12-27 | `ws.py`, `matches.py`, `simulator.py`, `ai_service.py`, `config.py` | Audit-fix patch: 200-ball WS replay cap, REST cursor cap, stale final-ball cycle scorecard, Ask missing 1st-innings/chase/first-name context, 3.0s cadence margin | Single-query WS DB fetch, default `limit=150` on REST cursor, missing `cycle_override`, `_last_match_results` in-memory drift | Paginated WS `since > 0` in 500-ball chunks; removed default cap on REST cursor replay; added `_innings_cache` keyed by `(match_id, cycle, innings)` validated by `last_seq` & removed `_last_match_results`; passed `cycle_override=state.match_cycle`; added `first_innings` + `chase` context, `_FIRST_NAMES`, and unmatched-subject refusal; lowered `DEMO_BALL_INTERVAL_SECONDS` to `2.5` |
| 2026-12-27 | `ai_service.py`, `moderation.py` | Empty-message `httpx`/`asyncio` failure logs & short 6s timeout on background batched Gemini commentary | Warning logs printed `{exc}` (blank for timeouts) and batched call timed out at 6s under load | Switched warning logs to `{type(exc).__name__}: {exc!r}` and increased batched background Gemini timeout to `httpx.Timeout(20.0, connect=5.0)` (Ask/Mod timeouts unchanged). Verified **`31 passed`** in `pytest` and live deploy (`0.204s` 50-client WSS fan-out, `150`-ball `since=0` cap, zero-gap replay, RBAC `403/200`) |

---

## AI Usage Log (Required for README.md)
- **Tools Used:** Gemini (architecture, planning, edge-case review), Claude (architecture stress-testing & review), Cursor / Claude Code (implementation & test scaffolding).
- **Human Verification:** All API contracts, SQL constraints, WebSocket replay ordering, numeric guardrails, and 50-client live load tests verified via `pytest` and manual testing.

---

## Final Pre-Submission Checklist
- [ ] Public GitHub repo created after Dec 21 with commits across multiple days
- [ ] Zero secrets in repo or Git history (`git log -p` checked)
- [ ] Live link works in an Incognito window (REST + WS + UI)
- [x] 50-client WS test passes on live Singapore URL (`0.204s` fan-out + ordered reconnect replay + `150`-ball `since=0` cap + RBAC `403/200`)
- [x] `README.md` has setup, `.env.example`, `fan` & `admin` test logins, feature status, 20k-ball window note, AI usage log
- [x] `ARCHITECTURE.md` has diagram, data model, and trade-offs
- [ ] Exact endpoint paths and response keys verified against brief
- [x] 10-min external health ping active on `/api/health`