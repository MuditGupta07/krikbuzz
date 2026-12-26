import json
import re
from collections import defaultdict
from decimal import Decimal, InvalidOperation
from typing import Any

import httpx
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app import db as db_mod
from app.config import get_settings
from app.engines.scorecard import compute_next_over, compute_run_rate, format_overs
from app.engines.ws_hub import ws_hub
from app.models import Ball, Match

VALID_INTENTS = frozenset(
    {
        "top_scorer",
        "bowler_stats",
        "current_score",
        "run_rate",
        "wickets",
        "over_summary",
        "unsupported",
    }
)

_NUMBER_RE = re.compile(r"\d+(?:\.\d+)?")

_UNSUPPORTED_KEYWORDS = (
    "weather",
    "rain",
    "temperature",
    "pitch",
    "stadium",
    "crowd",
    "umpire",
    "referee",
    "age",
    "old is",
    "born",
    "birthday",
    "wife",
    "married",
    "salary",
    "net worth",
    "height",
    "jersey",
    "coach",
    "owner",
    "prize",
    "ticket",
    "broadcast",
    "tv channel",
    "next match",
    "yesterday",
    "tomorrow",
    "world cup winner",
    "who will win",
    "prediction for the match",
    "stock",
    "capital of",
)


def _normalize_number_token(token: str) -> Decimal | None:
    try:
        return Decimal(token).normalize()
    except InvalidOperation:
        return None


def extract_numbers(text: str) -> set[Decimal]:
    nums: set[Decimal] = set()
    for match in _NUMBER_RE.findall(text or ""):
        val = _normalize_number_token(match)
        if val is not None:
            nums.add(val)
    return nums


def verify_numbers_grounded(candidate: str, source_stats: dict[str, Any]) -> bool:
    """
    Post-generation numeric guardrail.
    Returns False if `candidate` contains ANY number not present in `source_stats`.
    """
    candidate_nums = extract_numbers(candidate)
    if not candidate_nums:
        return True
    allowed_nums = extract_numbers(json.dumps(source_stats, default=str))
    return candidate_nums.issubset(allowed_nums)


def build_deterministic_commentary(ball: dict[str, Any]) -> str:
    over_label = f"{ball['over_number']}.{ball['ball_in_over']}"
    bowler = ball["bowler"]
    batter = ball["batter"]
    runs_off_bat = ball["runs_off_bat"]
    extras = ball["extras"]
    extra_type = ball.get("extra_type")
    total = f"{ball['total_runs']}/{ball['total_wickets']}"

    if ball.get("is_wicket"):
        wtype = ball.get("wicket_type") or "out"
        return f"{over_label}: WICKET! {bowler} removes {batter} ({wtype}). Score is now {total}."
    if extra_type == "wide":
        return f"{over_label}: Wide from {bowler} down the line, +{extras} extra. Score {total}."
    if extra_type == "noball":
        return f"{over_label}: No-ball from {bowler}! {batter} adds {runs_off_bat} off the bat (+{extras} extra). Score {total}."
    if runs_off_bat == 6:
        return f"{over_label}: SIX! {batter} launches {bowler} over the ropes! Score {total}."
    if runs_off_bat == 4:
        return f"{over_label}: FOUR! {batter} cracks {bowler} to the boundary. Score {total}."
    if runs_off_bat == 0 and extras == 0:
        return f"{over_label}: Dot ball. Tight line from {bowler} to {batter}. Score {total}."
    total_ball_runs = runs_off_bat + extras
    unit = "run" if total_ball_runs == 1 else "runs"
    return f"{over_label}: {bowler} to {batter}, {total_ball_runs} {unit}. Score {total}."


async def _call_groq_text(prompt: str, timeout: float, max_tokens: int = 120) -> str | None:
    settings = get_settings()
    if not settings.GROQ_API_KEY:
        return None
    try:
        async with httpx.AsyncClient(timeout=timeout) as client:
            resp = await client.post(
                "https://api.groq.com/openai/v1/chat/completions",
                headers={"Authorization": f"Bearer {settings.GROQ_API_KEY}"},
                json={
                    "model": "llama-3.1-8b-instant",
                    "messages": [{"role": "user", "content": prompt}],
                    "temperature": 0.2,
                    "max_tokens": max_tokens,
                },
            )
            if resp.status_code != 200:
                return None
            data = resp.json()
            text = (
                data.get("choices", [{}])[0]
                .get("message", {})
                .get("content", "")
                .strip()
            )
            return text or None
    except Exception:
        return None


async def _call_gemini_text(prompt: str, timeout: float, max_tokens: int = 180) -> str | None:
    settings = get_settings()
    if not settings.GEMINI_API_KEY:
        return None
    try:
        url = (
            "https://generativelanguage.googleapis.com/v1beta/models/"
            f"gemini-2.0-flash:generateContent?key={settings.GEMINI_API_KEY}"
        )
        async with httpx.AsyncClient(timeout=timeout) as client:
            resp = await client.post(
                url,
                json={
                    "contents": [{"parts": [{"text": prompt}]}],
                    "generationConfig": {"temperature": 0.2, "maxOutputTokens": max_tokens},
                },
            )
            if resp.status_code != 200:
                return None
            data = resp.json()
            text = (
                data.get("candidates", [{}])[0]
                .get("content", {})
                .get("parts", [{}])[0]
                .get("text", "")
                .strip()
            )
            return text or None
    except Exception:
        return None


async def generate_and_broadcast_commentary(
    ball_payload: dict[str, Any],
    force_llm: bool = False,
    session_factory=None,
) -> str:
    """
    Generate 1-line commentary strictly from ball JSON, persist to balls.commentary,
    and broadcast `"type": "commentary"`.
    Active-Listener Gate: only calls Groq when WS clients are connected or force_llm=True.
    """
    factory = session_factory or db_mod.async_session_factory
    match_id = ball_payload["match_id"]
    seq = ball_payload["seq"]

    commentary: str | None = None
    has_listeners = ws_hub.active_client_count(match_id) > 0
    if has_listeners or force_llm:
        slim_ball = {
            "over": f"{ball_payload['over_number']}.{ball_payload['ball_in_over']}",
            "batter": ball_payload["batter"],
            "bowler": ball_payload["bowler"],
            "runs_off_bat": ball_payload["runs_off_bat"],
            "extras": ball_payload["extras"],
            "extra_type": ball_payload.get("extra_type"),
            "is_wicket": ball_payload.get("is_wicket"),
            "wicket_type": ball_payload.get("wicket_type"),
            "total_runs": ball_payload["total_runs"],
            "total_wickets": ball_payload["total_wickets"],
            "overs": ball_payload["overs"],
        }
        prompt = (
            "Write ONE crisp, exciting cricket commentary sentence (max 22 words) "
            "using ONLY the facts and numbers in this ball JSON. Do not invent anything.\n"
            f"{json.dumps(slim_ball)}"
        )
        candidate = await _call_groq_text(prompt, timeout=2.0, max_tokens=60)
        if candidate and verify_numbers_grounded(candidate, slim_ball):
            commentary = candidate.replace("\n", " ").strip()

    if not commentary:
        commentary = build_deterministic_commentary(ball_payload)

    async with factory() as db:
        await db.execute(
            update(Ball)
            .where(Ball.match_id == match_id, Ball.seq == seq)
            .values(commentary=commentary)
        )
        await db.commit()

    ws_hub.update_ball_commentary(match_id, seq, commentary)
    ws_hub.broadcast(
        match_id,
        {
            "type": "commentary",
            "match_id": match_id,
            "seq": seq,
            "commentary": commentary,
        },
    )
    return commentary


def _compute_stats_from_balls(
    balls: list[Ball],
    match_cycle: int,
    innings: int,
) -> dict[str, Any]:
    if not balls:
        return {
            "match_cycle": match_cycle,
            "innings": innings,
            "score": "0/0",
            "runs": 0,
            "wickets": 0,
            "legal_balls": 0,
            "overs": "0.0",
            "run_rate": 0.0,
            "nextOver": 0,
            "total_deliveries": 0,
            "fours": 0,
            "sixes": 0,
            "top_scorer": None,
            "top_wicket_taker": None,
            "batters": {},
            "bowlers": {},
            "recent_overs": [],
        }

    latest = balls[-1]
    runs = latest.total_runs
    wickets = latest.total_wickets
    legal_balls = latest.legal_balls

    batters: dict[str, dict[str, Any]] = defaultdict(
        lambda: {"runs": 0, "balls": 0, "fours": 0, "sixes": 0, "strike_rate": 0.0}
    )
    bowlers: dict[str, dict[str, Any]] = defaultdict(
        lambda: {
            "runs_conceded": 0,
            "legal_balls": 0,
            "overs": "0.0",
            "wickets": 0,
            "economy": 0.0,
        }
    )
    over_totals: dict[int, dict[str, int]] = defaultdict(lambda: {"runs": 0, "wickets": 0})
    fours = 0
    sixes = 0

    for b in balls:
        bat = batters[b.batter]
        bat["runs"] += b.runs_off_bat
        if b.extra_type != "wide":
            bat["balls"] += 1
        if b.runs_off_bat == 4:
            bat["fours"] += 1
            fours += 1
        elif b.runs_off_bat == 6:
            bat["sixes"] += 1
            sixes += 1

        bowl = bowlers[b.bowler]
        conceded = b.runs_off_bat + (
            b.extras if b.extra_type not in ("bye", "legbye") else 0
        )
        bowl["runs_conceded"] += conceded
        if b.is_legal:
            bowl["legal_balls"] += 1
        if b.is_wicket:
            bowl["wickets"] += 1

        ov = over_totals[b.over_number]
        ov["runs"] += b.runs_off_bat + b.extras
        if b.is_wicket:
            ov["wickets"] += 1

    for stats in batters.values():
        stats["strike_rate"] = (
            round((stats["runs"] * 100) / stats["balls"], 2) if stats["balls"] else 0.0
        )
    for stats in bowlers.values():
        stats["overs"] = format_overs(stats["legal_balls"])
        stats["economy"] = compute_run_rate(stats["runs_conceded"], stats["legal_balls"])

    top_scorer_item = max(
        batters.items(), key=lambda kv: (kv[1]["runs"], -kv[1]["balls"]), default=None
    )
    top_scorer = (
        {
            "name": top_scorer_item[0],
            "runs": top_scorer_item[1]["runs"],
            "balls": top_scorer_item[1]["balls"],
        }
        if top_scorer_item
        else None
    )

    top_bowler_item = max(
        bowlers.items(),
        key=lambda kv: (kv[1]["wickets"], -kv[1]["runs_conceded"]),
        default=None,
    )
    top_wicket_taker = (
        {
            "name": top_bowler_item[0],
            "wickets": top_bowler_item[1]["wickets"],
            "runs_conceded": top_bowler_item[1]["runs_conceded"],
        }
        if top_bowler_item
        else None
    )

    recent_overs = [
        {
            "over_number": ov_num,
            "display_over": ov_num + 1,
            "runs": ov_data["runs"],
            "wickets": ov_data["wickets"],
        }
        for ov_num, ov_data in sorted(over_totals.items())[-5:]
    ]

    return {
        "match_cycle": match_cycle,
        "innings": innings,
        "score": f"{runs}/{wickets}",
        "runs": runs,
        "wickets": wickets,
        "legal_balls": legal_balls,
        "overs": format_overs(legal_balls),
        "run_rate": compute_run_rate(runs, legal_balls),
        "nextOver": compute_next_over(legal_balls),
        "total_deliveries": len(balls),
        "fours": fours,
        "sixes": sixes,
        "top_scorer": top_scorer,
        "top_wicket_taker": top_wicket_taker,
        "batters": dict(batters),
        "bowlers": dict(bowlers),
        "recent_overs": recent_overs,
    }


async def compute_match_stats(db: AsyncSession, match_id: str) -> dict[str, Any]:
    match_res = await db.execute(select(Match).where(Match.id == match_id))
    match = match_res.scalar_one_or_none()
    if match is None:
        raise ValueError(f"Match '{match_id}' not found")

    res = await db.execute(
        select(Ball)
        .where(
            Ball.match_id == match_id,
            Ball.match_cycle == match.current_cycle,
            Ball.innings == match.current_innings,
        )
        .order_by(Ball.seq.asc())
    )
    balls = list(res.scalars().all())
    innings_stats = _compute_stats_from_balls(
        balls, match.current_cycle, match.current_innings
    )
    # If the innings just rolled over and has 0 balls, fall back to previous innings in same cycle
    if not balls and match.current_innings == 2:
        prev_res = await db.execute(
            select(Ball)
            .where(
                Ball.match_id == match_id,
                Ball.match_cycle == match.current_cycle,
                Ball.innings == 1,
            )
            .order_by(Ball.seq.asc())
        )
        prev_balls = list(prev_res.scalars().all())
        if prev_balls:
            innings_stats = _compute_stats_from_balls(
                prev_balls, match.current_cycle, 1
            )

    innings_stats["match_id"] = match.id
    innings_stats["title"] = match.title
    innings_stats["team_a"] = match.team_a
    innings_stats["team_b"] = match.team_b
    return innings_stats


def classify_intent_local(question: str) -> str:
    q = (question or "").strip().lower()
    if not q:
        return "unsupported"

    for kw in _UNSUPPORTED_KEYWORDS:
        if kw in q:
            return "unsupported"

    if any(
        k in q
        for k in ("top scorer", "highest scorer", "most runs", "leading scorer", "best batter", "who scored the most")
    ):
        return "top_scorer"
    if any(
        k in q
        for k in ("bowler", "most wickets", "leading wicket", "best bowling", "economy", "wicket taker")
    ):
        return "bowler_stats"
    if any(k in q for k in ("run rate", "rpo", "scoring rate")):
        return "run_rate"
    if any(k in q for k in ("how many wickets", "wickets fallen", "wickets down", "wicket")):
        return "wickets"
    if any(k in q for k in ("last over", "recent over", "over summary", "previous over", "this over", "overs")):
        return "over_summary"
    if any(k in q for k in ("score", "runs", "total", "status", "summary", "how many")):
        return "current_score"

    return "unsupported"


async def classify_intent(question: str) -> str:
    local = classify_intent_local(question)
    if local == "unsupported":
        # Check whether the question explicitly mentions an out-of-scope keyword
        q = (question or "").lower()
        if any(kw in q for kw in _UNSUPPORTED_KEYWORDS):
            return "unsupported"

    settings = get_settings()
    if settings.GEMINI_API_KEY or settings.GROQ_API_KEY:
        prompt = (
            "Classify this cricket question into EXACTLY ONE of these intents:\n"
            "top_scorer, bowler_stats, current_score, run_rate, wickets, over_summary, unsupported\n"
            "Use 'unsupported' for anything outside live ball-by-ball stats "
            "(weather, player age, pitch report, predictions, history, etc.).\n"
            "Reply with ONLY the intent label.\n\n"
            f"Question: {question}"
        )
        raw = await _call_gemini_text(prompt, timeout=3.0, max_tokens=16)
        if raw is None:
            raw = await _call_groq_text(prompt, timeout=2.5, max_tokens=16)
        if raw:
            label = raw.strip().lower().splitlines()[0].strip("` .")
            if label in VALID_INTENTS:
                return label

    return local


def build_deterministic_answer(intent: str, stats: dict[str, Any]) -> str:
    if intent == "unsupported":
        return (
            "I can only answer questions using the stored live match statistics "
            "(score, run rate, wickets, top scorer, bowler stats, and recent overs). "
            "I don't have data to answer that question."
        )

    if stats.get("total_deliveries", 0) == 0:
        return "No deliveries have been bowled yet in the current innings. Score is 0/0 (0.0 overs)."

    if intent == "top_scorer":
        top = stats.get("top_scorer")
        if not top:
            return "No batting data is available yet."
        return (
            f"{top['name']} is the top scorer with {top['runs']} runs "
            f"off {top['balls']} balls."
        )

    if intent == "bowler_stats":
        top_b = stats.get("top_wicket_taker")
        if not top_b:
            return "No bowling data is available yet."
        b_full = stats.get("bowlers", {}).get(top_b["name"], {})
        return (
            f"{top_b['name']} leads the bowling with {top_b['wickets']} wickets "
            f"for {top_b['runs_conceded']} runs in {b_full.get('overs', '0.0')} overs "
            f"(economy {b_full.get('economy', 0.0)})."
        )

    if intent == "run_rate":
        return (
            f"The current run rate is {stats['run_rate']} "
            f"with a score of {stats['runs']}/{stats['wickets']} in {stats['overs']} overs."
        )

    if intent == "wickets":
        return (
            f"{stats['wickets']} wickets have fallen so far, "
            f"with the score at {stats['runs']}/{stats['wickets']} ({stats['overs']} overs)."
        )

    if intent == "over_summary":
        recent = stats.get("recent_overs") or []
        if not recent:
            return "No completed or started overs are recorded yet."
        parts = [
            f"Over {o['display_over']}: {o['runs']} runs, {o['wickets']} wickets"
            for o in recent[-3:]
        ]
        return "Recent overs — " + "; ".join(parts) + "."

    # current_score
    return (
        f"Score is {stats['runs']}/{stats['wickets']} in {stats['overs']} overs "
        f"(run rate {stats['run_rate']})."
    )


async def answer_match_question(
    db: AsyncSession, match_id: str, question: str
) -> dict[str, Any]:
    stats = await compute_match_stats(db, match_id)
    intent = await classify_intent(question)

    if intent == "unsupported":
        return {
            "intent": "unsupported",
            "answer": build_deterministic_answer("unsupported", stats),
            "grounded": True,
        }

    fallback_answer = build_deterministic_answer(intent, stats)
    settings = get_settings()
    if not (settings.GEMINI_API_KEY or settings.GROQ_API_KEY):
        return {
            "intent": intent,
            "answer": fallback_answer,
            "grounded": True,
        }

    prompt = (
        "Answer the user's cricket question in 1-2 concise sentences using ONLY "
        "the numbers and names in this JSON stats object. Never invent or calculate new numbers.\n\n"
        f"Question: {question}\n"
        f"Stats: {json.dumps(stats)}"
    )
    candidate = await _call_gemini_text(prompt, timeout=5.0, max_tokens=120)
    if candidate is None:
        candidate = await _call_groq_text(prompt, timeout=3.0, max_tokens=120)

    if candidate and verify_numbers_grounded(candidate, stats):
        return {
            "intent": intent,
            "answer": candidate.strip(),
            "grounded": True,
        }

    return {
        "intent": intent,
        "answer": fallback_answer,
        "grounded": True,
    }


def _build_deterministic_innings_summary(stats: dict[str, Any]) -> list[str]:
    highlights = [
        f"Final innings score: {stats['runs']}/{stats['wickets']} in {stats['overs']} overs (RR {stats['run_rate']})."
    ]
    top_s = stats.get("top_scorer")
    if top_s:
        highlights.append(
            f"Top scorer: {top_s['name']} with {top_s['runs']} off {top_s['balls']} balls."
        )
    else:
        highlights.append(f"Boundaries hit: {stats['fours']} fours and {stats['sixes']} sixes.")

    top_b = stats.get("top_wicket_taker")
    if top_b:
        highlights.append(
            f"Top bowler: {top_b['name']} took {top_b['wickets']} wickets for {top_b['runs_conceded']} runs."
        )
    else:
        highlights.append(f"Boundaries hit: {stats['fours']} fours and {stats['sixes']} sixes.")
    return highlights[:3]


async def generate_and_broadcast_innings_summary(
    match_id: str,
    match_cycle: int,
    innings: int,
    session_factory=None,
) -> dict[str, Any]:
    factory = session_factory or db_mod.async_session_factory
    async with factory() as db:
        res = await db.execute(
            select(Ball)
            .where(
                Ball.match_id == match_id,
                Ball.match_cycle == match_cycle,
                Ball.innings == innings,
            )
            .order_by(Ball.seq.asc())
        )
        balls = list(res.scalars().all())
        stats = _compute_stats_from_balls(balls, match_cycle, innings)

    highlights = _build_deterministic_innings_summary(stats)
    summary_text = " ".join(highlights)

    settings = get_settings()
    if settings.GROQ_API_KEY or settings.GEMINI_API_KEY:
        prompt = (
            "Write a concise 3-bullet innings summary using ONLY the numbers and names "
            "from this JSON. Do not invent any numbers.\n"
            f"{json.dumps(stats)}"
        )
        candidate = await _call_groq_text(prompt, timeout=3.0, max_tokens=160)
        if candidate is None:
            candidate = await _call_gemini_text(prompt, timeout=4.0, max_tokens=160)
        if candidate and verify_numbers_grounded(candidate, stats):
            lines = [
                ln.lstrip("-•*0123456789. ").strip()
                for ln in candidate.splitlines()
                if ln.strip()
            ]
            if lines:
                highlights = lines[:3]
                summary_text = " ".join(highlights)

    payload = {
        "type": "innings_summary",
        "match_id": match_id,
        "match_cycle": match_cycle,
        "innings": innings,
        "highlights": highlights,
        "summary": summary_text,
    }
    ws_hub.broadcast(match_id, payload)
    return payload
