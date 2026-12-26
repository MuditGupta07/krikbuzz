# 01 — Project Specification: Krikbuzz Live

## Overview
**Event:** AccioJob India AI Open 2026 — Round 2 (Full Stack Developer · Build Level)
**Deadline:** Sunday, Dec 27, 2026 · 11:59 PM IST
**Evaluation:** 50% Live Link & Automated Tests + 50% 20-Minute AI Walkthrough
**Goal:** Build a real-time, mobile-first cricket match centre with AI commentary, grounded Q&A, over predictions, live leaderboard, and moderated fan chat.

---

## Exact Required Contract (Automated Tests Hit These Directly)
All endpoints and WebSocket routes MUST live on the **same single origin** (`https://<host>` and `wss://<host>`).

| Method / Proto | Path | Request / Query | Expected Response / Behavior |
| :--- | :--- | :--- | :--- |
| `GET` | `/api/health` | — | `200 OK` → `{ "status": "ok" }` |
| `POST` | `/api/auth/signup` | `{ email, password, name }` | `201/200` → `{ "token": "...", "user": { id, email, name, role } }` |
| `POST` | `/api/auth/login` | `{ email, password }` | `200` → `{ "token": "...", "user": { id, email, name, role } }` |
| `GET` | `/api/matches` | — | `200` → List of matches (always includes `id: "demo"`) |
| `GET` | `/api/matches/:id/balls` | `?since=<seq>` | `200` → `{ "balls": [...] }` (every ball strictly after `seq`, ordered ASC) |
| `WS` | `/ws` | `?matchId=<id>&since=<seq>` | JSON messages; every ball has `"type": "ball"` and strictly increasing integer `"seq"` |
| `POST` | `/api/matches/:id/predictions` | `{ innings, over, bucket }` | Bearer auth. `bucket` ∈ `{"0-5", "6-10", "11+"}`. Reject if over started or duplicate. |
| `GET` | `/api/matches/:id/leaderboard` | — | `200` → Ranked users with points for the match |
| `POST` | `/api/matches/:id/chat` | `{ text }` | Bearer auth. Rate limit: 5 msgs / 10s (`429`). Abusive content blocked (`422`). |
| `POST` | `/api/matches/:id/ask` | `{ question }` | `200` → `{ "answer": "..." }` grounded strictly in stored match data |
| `POST` | `/api/matches/:id/simulate` | Optional ball payload | Bearer auth. **Admin only** (`403` for `fan`, `401` if unauthenticated). |

---

## Requirements & Scoring Rubric (130 Points Total)

### Mandatory (100 Points)
- **M1 Auth & Roles (10 pts):** Signup/login with JWT Bearer tokens; `fan` and `admin` roles enforced server-side.
- **M2 Live Feed & Data Model (12 pts):** Always-live `demo` match emitting ≥1 ball every 3s, looping forever. Every delivery stored with strictly increasing `seq`. Scoreboard: runs, wickets, overs (legal balls only: `legal // 6`.`legal % 6`), run rate — exact to the ball.
- **M3 Realtime & Replay (20 pts):** WebSocket fan-out to 50 concurrent clients within <1s. Reconnecting client passes `since=<seq>` and receives every missed ball in exact order *before* live balls (zero gaps, zero duplicates).
- **M4 Predictions & Leaderboard (15 pts):** Fans predict next over's runs bucket (`0-5`, `6-10`, `11+`). Locked once over starts; max 1 prediction per fan per over. Auto-scored on over completion: **10 pts** exact, **3 pts** adjacent bucket. Live leaderboard.
- **M5 Fan Chat (10 pts):** Realtime chat per match via WS, sliding-window rate limit (**5 msgs / 10s** → `429`), AI + heuristic moderation blocking abuse (**HTTP `422`**).
- **M6 AI Features (18 pts):**
  - **(a) Commentary:** 1-line AI commentary per ball generated strictly from ball JSON, executed asynchronously (never blocks the live ball feed).
  - **(b) Ask the Match:** Answers questions like *"who is the top scorer?"* from computed DB stats only; never invents numbers; explicitly refuses questions the data cannot answer.
- **M7 Product Quality & Engineering (15 pts):** Mobile-first responsive UI, loading/empty/error states, keyboard & screen-reader basics (ARIA), unit + contract tests, clean Git history, `README.md`, `ARCHITECTURE.md`.

### Good to Have
- **G2 AI Innings Summary:** Async 3-highlight summary generated when an innings ends.
- *(G1 Redis Pub/Sub multi-instance scaling: deferred unless all 130 core+bonus points are verified live.)*

### Bonus (+30 Points)
- **B1 Voice "Ask the Match":** Browser Web Speech API (`SpeechRecognition` + optional `SpeechSynthesis`) integrated into the Ask UI.
- **B2 PWA Offline Scorecard:** `vite-plugin-pwa` manifest + Workbox service worker + `localStorage` scorecard cache with offline banner and automatic `?since=<seq>` catch-up on reconnect.

---

## Pre-Submission Hard Requirements
- Public GitHub repo created after Dec 21, 12 AM IST, with commits spread across the build days.
- Zero secrets in repo or Git history.
- Live link works in an **incognito window** without manual intervention and stays up until **Jan 31, 2027**.
- `README.md` includes: setup, `.env.example`, test logins (`fan` + `admin`), feature status, AI usage log.
- `ARCHITECTURE.md` includes: diagram, data model, trade-offs.