# 05 — Engineering Log, Bugs & AI Usage Tracker

> Keep this updated after every slice. Log only real bugs encountered during implementation here—architectural choices belong in `03_DECISIONS_AND_CONSTRAINTS.md`.

## Sprint Status
- [ ] Slice 1: Auth, Ball APIs, WebSocket Replay & Early Live Deploy (Singapore)
- [ ] Slice 2: Predictions (`nextOver`), Leaderboard & Moderated Fan Chat
- [ ] Slice 3: Grounded AI (Intent-Routed Ask, Gated Commentary) & Mobile UI
- [ ] Slice 4: Bonus (Voice Ask), Final Live Verification, Docs & Submit

---

## Real Bugs Encountered & Fixes (Walkthrough Goldmine)
| Date | Area | What Broke | Root Cause | Fix & Verification |
| :--- | :--- | :--- | :--- | :--- |
| | | | | |

---

## AI Usage Log (Required for README.md)
- **Tools Used:** Gemini (architecture, planning, edge-case review), Claude (architecture stress-testing & review), Cursor / Claude Code (implementation & test scaffolding).
- **Human Verification:** All API contracts, SQL constraints, WebSocket replay ordering, numeric guardrails, and 50-client live load tests verified via `pytest` and manual testing.

---

## Final Pre-Submission Checklist
- [ ] Public GitHub repo created after Dec 21 with commits across multiple days
- [ ] Zero secrets in repo or Git history (`git log -p` checked)
- [ ] Live link works in an Incognito window (REST + WS + UI)
- [ ] 50-client WS test passes on live Singapore URL (<1s fan-out + ordered reconnect replay)
- [ ] `README.md` has setup, `.env.example`, `fan` & `admin` test logins, feature status, 20k-ball window note, AI usage log
- [ ] `ARCHITECTURE.md` has diagram, data model, and trade-offs
- [ ] Exact endpoint paths and response keys verified against brief
- [ ] 10-min external health ping active on `/api/health`