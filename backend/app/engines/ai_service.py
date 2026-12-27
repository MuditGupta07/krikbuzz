import json
import logging
import re
import time
from collections import defaultdict
from decimal import Decimal, InvalidOperation
from typing import Any, Literal

import httpx
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app import db as db_mod
from app.config import get_settings
from app.engines.scorecard import compute_next_over, compute_run_rate, format_overs
from app.engines.ws_hub import ws_hub
from app.models import Ball, Match

logger = logging.getLogger("krikbuzz.ai")

LanguageCode = Literal["en", "hinglish", "hi"]

# Active model routing
GEMINI_FLASH_LITE_MODEL = "gemini-3.1-flash-lite"
GROQ_MODERATION_MODEL = "openai/gpt-oss-20b"
GROQ_ANALYST_MODEL = "openai/gpt-oss-120b"
DEFAULT_429_COOLDOWN_SECONDS = 300.0  # 5 minutes

# Per-model 429 cooldown expirations (monotonic seconds)
_model_cooldowns: dict[str, float] = {}
# Per-match over buffer for batched end-of-over commentary
_over_commentary_buffers: dict[str, list[dict[str, Any]]] = defaultdict(list)


def is_model_on_cooldown(model: str) -> bool:
    expires_at = _model_cooldowns.get(model, 0.0)
    if expires_at <= 0.0:
        return False
    if time.monotonic() < expires_at:
        return True
    _model_cooldowns.pop(model, None)
    return False


def _parse_retry_after(value: str | None) -> float:
    if not value:
        return DEFAULT_429_COOLDOWN_SECONDS
    try:
        parsed = float(value.strip())
        if parsed > 0:
            return parsed
    except ValueError:
        pass
    return DEFAULT_429_COOLDOWN_SECONDS


def mark_model_rate_limited(model: str, retry_after: str | None = None) -> float:
    """Cool down ONLY the given model on HTTP 429 and log once."""
    cooldown = _parse_retry_after(retry_after)
    already_cooling = is_model_on_cooldown(model)
    _model_cooldowns[model] = time.monotonic() + cooldown
    if not already_cooling:
        logger.warning(
            "Model %s returned 429; cooling down for %.0fs", model, cooldown
        )
    return cooldown


def reset_cooldowns() -> None:
    _model_cooldowns.clear()


def reset_over_buffers(match_id: str | None = None) -> None:
    if match_id is None:
        _over_commentary_buffers.clear()
    else:
        _over_commentary_buffers.pop(match_id, None)


def _parse_json_object(raw: str) -> dict[str, Any] | None:
    if not raw:
        return None
    cleaned = raw.strip()
    if cleaned.startswith("```"):
        cleaned = re.sub(r"^```(?:json)?\s*", "", cleaned, flags=re.IGNORECASE)
        cleaned = re.sub(r"\s*```$", "", cleaned).strip()
    try:
        parsed = json.loads(cleaned)
        return parsed if isinstance(parsed, dict) else None
    except json.JSONDecodeError:
        start = cleaned.find("{")
        end = cleaned.rfind("}")
        if start != -1 and end > start:
            try:
                parsed = json.loads(cleaned[start : end + 1])
                return parsed if isinstance(parsed, dict) else None
            except json.JSONDecodeError:
                return None
    return None

_NUMBER_RE = re.compile(r"\d+(?:\.\d+)?")

_UNSUPPORTED_KEYWORDS = (
    "weather",
    "rain",
    "temperature",
    "pitch report",
    "stadium capacity",
    "crowd size",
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
    "prize money",
    "ticket",
    "broadcast",
    "tv channel",
    "next match",
    "yesterday",
    "tomorrow",
    "world cup",
    "past tournament",
    "history of",
    "biography",
    "capital of",
    "stock price",
    "who will win",
    "prediction for the match",
    "trivia",
)

_UNSUPPORTED_RE = re.compile(
    r"\b(?:" + "|".join(re.escape(kw) for kw in _UNSUPPORTED_KEYWORDS) + r")\b",
    re.IGNORECASE,
)

# Famous players NOT in default IND/AUS T20 demo roster (for explicit unknown-player refusals)
_KNOWN_EXTERNAL_PLAYERS = (
    "ms dhoni",
    "m.s. dhoni",
    "dhoni",
    "sachin tendulkar",
    "tendulkar",
    "sachin",
    "babar azam",
    "babar",
    "kane williamson",
    "williamson",
    "ben stokes",
    "stokes",
    "joe root",
    "shaheen afridi",
    "rashid khan",
    "kagiso rabada",
    "trent boult",
    "AB de Villiers",
    "chris gayle",
    "shane warne",
    "ricky ponting",
    "brain lara",
    "brian lara",
    "sourav ganguly",
    "rahul dravid",
    "shubman gill",
    "s. gill",
    "sanjay manjrekar",
)

_REFUSAL_MESSAGES: dict[str, str] = {
    "en": (
        "I don't have that information in the current match data. "
        "I can only analyze live scores, batters, bowlers, overs, boundaries, extras, "
        "and ball-by-ball action from this match."
    ),
    "hinglish": (
        "Yeh information current match data mein available nahi hai. "
        "Main sirf is match ke live score, batters, bowlers, overs, boundaries, extras, "
        "aur ball-by-ball stats ka analysis kar sakta hoon."
    ),
    "hi": (
        "यह जानकारी वर्तमान मैच डेटा में उपलब्ध नहीं है। "
        "मैं केवल इस मैच के लाइव स्कोर, बल्लेबाज़ों, गेंदबाज़ों, ओवर, चौकों-छक्कों, "
        "एक्स्ट्रा और गेंद-दर-गेंद आंकड़ों का विश्लेषण कर सकता हूँ।"
    ),
}

_UNKNOWN_PLAYER_REFUSALS: dict[str, str] = {
    "en": "That player is not in the current match.",
    "hinglish": "Yeh player current match mein nahi khel raha hai.",
    "hi": "वह खिलाड़ी वर्तमान मैच में नहीं है।",
}

_LANGUAGE_INSTRUCTIONS: dict[str, str] = {
    "en": "Respond in crisp, sharp English.",
    "hinglish": "Respond in natural Hinglish (Hindi written in Roman/Latin script mixed with cricket English terms).",
    "hi": "Respond in clear Hindi (Devanagari script) using natural cricket broadcast terms.",
}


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


def _build_allowed_numbers(source_stats: dict[str, Any]) -> set[Decimal]:
    allowed = extract_numbers(json.dumps(source_stats, default=str))

    if "fours" in source_stats and "sixes" in source_stats:
        fours = int(source_stats.get("fours") or 0)
        sixes = int(source_stats.get("sixes") or 0)
        allowed.add(Decimal(fours + sixes).normalize())
        allowed.add(Decimal(fours * 4 + sixes * 6).normalize())

    over_by_over = source_stats.get("over_by_over") or []
    if isinstance(over_by_over, list) and over_by_over:
        last_3 = over_by_over[-3:]
        allowed.add(Decimal(sum(int(o.get("runs", 0)) for o in last_3)).normalize())
        allowed.add(Decimal(sum(int(o.get("wickets", 0)) for o in last_3)).normalize())
        allowed.add(Decimal(sum(int(o.get("fours", 0)) for o in last_3)).normalize())
        allowed.add(Decimal(sum(int(o.get("sixes", 0)) for o in last_3)).normalize())
        allowed.add(
            Decimal(
                sum(int(o.get("fours", 0)) + int(o.get("sixes", 0)) for o in last_3)
            ).normalize()
        )
        allowed.add(Decimal(len(over_by_over)).normalize())

    batters = source_stats.get("batters") or {}
    if isinstance(batters, dict) and len(batters) >= 2:
        sorted_bats = sorted(
            batters.values(),
            key=lambda b: (b.get("runs", 0), b.get("strike_rate", 0)),
            reverse=True,
        )
        top_two = sorted_bats[:2]
        run_diff = abs(int(top_two[0].get("runs", 0)) - int(top_two[1].get("runs", 0)))
        sr_diff = round(
            abs(
                float(top_two[0].get("strike_rate", 0.0))
                - float(top_two[1].get("strike_rate", 0.0))
            ),
            2,
        )
        allowed.add(Decimal(str(run_diff)).normalize())
        allowed.add(Decimal(str(sr_diff)).normalize())
        allowed.add(Decimal(str(round(sr_diff, 1))).normalize())
        allowed.add(Decimal(str(round(sr_diff))).normalize())

    return allowed


def verify_numbers_grounded(candidate: str, source_stats: dict[str, Any]) -> bool:
    """
    Post-generation numeric guardrail.
    Returns False if `candidate` contains ANY number not present in `source_stats`
    (or safely derivable from it such as boundary totals and top-2 deltas).
    """
    candidate_nums = extract_numbers(candidate)
    if not candidate_nums:
        return True
    allowed_nums = _build_allowed_numbers(source_stats)
    return candidate_nums.issubset(allowed_nums)


def build_deterministic_commentary(ball: dict[str, Any]) -> str:
    over_label = f"{ball['over_number']}.{ball['ball_in_over']}"
    bowler = ball["bowler"]
    batter = ball["batter"]
    runs_off_bat = ball["runs_off_bat"]
    extras = ball["extras"]
    extra_type = ball.get("extra_type")
    total = f"{ball['total_runs']}/{ball['total_wickets']}"
    seq = int(ball.get("seq") or 0)

    if ball.get("is_wicket"):
        wtype = ball.get("wicket_type") or "out"
        templates = (
            f"{over_label}: WICKET! {bowler} strikes — {batter} departs ({wtype})! Score {total}.",
            f"{over_label}: Gone! Big breakthrough for {bowler}, {batter} is {wtype}. Now {total}.",
            f"{over_label}: OUT! {bowler} outsmarts {batter} ({wtype}) as pressure builds at {total}.",
        )
        return templates[seq % len(templates)]

    if extra_type == "wide":
        templates = (
            f"{over_label}: Wide from {bowler} drifting outside the line, +{extras} extra. Score {total}.",
            f"{over_label}: Too wide from {bowler}! Umpire stretches arms for +{extras} extra. Total {total}.",
        )
        return templates[seq % len(templates)]

    if extra_type == "noball":
        templates = (
            f"{over_label}: NO-BALL from {bowler}! {batter} collects {runs_off_bat} off the bat (+{extras} extra). Score {total}.",
            f"{over_label}: Overstepped! {bowler} concedes a no-ball (+{extras} extra), {runs_off_bat} off the bat. Total {total}.",
        )
        return templates[seq % len(templates)]

    if runs_off_bat == 6:
        templates = (
            f"{over_label}: SIX! {batter} launches {bowler} cleanly over the ropes! Score {total}.",
            f"{over_label}: MASSIVE! {batter} deposits {bowler} deep into the stands for six! {total}.",
            f"{over_label}: Maximum! Pure timing from {batter} off {bowler} — straight into the night sky. {total}.",
        )
        return templates[seq % len(templates)]

    if runs_off_bat == 4:
        templates = (
            f"{over_label}: FOUR! {batter} cracks {bowler} through the gap to the fence. Score {total}.",
            f"{over_label}: Crisp boundary! {batter} puts {bowler} away for four. Now {total}.",
            f"{over_label}: Screaming drive from {batter} off {bowler} — races away for four! {total}.",
        )
        return templates[seq % len(templates)]

    if runs_off_bat == 0 and extras == 0:
        templates = (
            f"{over_label}: Dot ball. Tight line from {bowler} keeps {batter} quiet at {total}.",
            f"{over_label}: Well bowled! {bowler} hits a hard length, no run for {batter}. Score {total}.",
            f"{over_label}: Solid defense by {batter} off {bowler}, keeping the pressure steady. {total}.",
        )
        return templates[seq % len(templates)]

    total_ball_runs = runs_off_bat + extras
    unit = "run" if total_ball_runs == 1 else "runs"
    templates = (
        f"{over_label}: {bowler} to {batter}, nudged away for {total_ball_runs} {unit}. Score {total}.",
        f"{over_label}: Smart rotation! {batter} works {bowler} into space for {total_ball_runs} {unit}. Total {total}.",
        f"{over_label}: {batter} keeps the scoreboard ticking off {bowler}, {total_ball_runs} {unit}. Now {total}.",
    )
    return templates[seq % len(templates)]


async def _call_groq_text(
    prompt: str,
    timeout: float,
    max_completion_tokens: int = 600,
    model: str = GROQ_ANALYST_MODEL,
) -> str | None:
    settings = get_settings()
    if not settings.GROQ_API_KEY or is_model_on_cooldown(model):
        return None
    payload: dict[str, Any] = {
        "model": model,
        "messages": [{"role": "user", "content": prompt}],
        "temperature": 0.25,
        "max_completion_tokens": max_completion_tokens,
    }
    if model.startswith("openai/gpt-oss"):
        payload["reasoning_effort"] = "low"

    try:
        async with httpx.AsyncClient(timeout=timeout) as client:
            resp = await client.post(
                "https://api.groq.com/openai/v1/chat/completions",
                headers={"Authorization": f"Bearer {settings.GROQ_API_KEY}"},
                json=payload,
            )
            if resp.status_code == 429:
                mark_model_rate_limited(model, resp.headers.get("retry-after"))
                return None
            if resp.status_code != 200:
                logger.warning(
                    "Groq (%s) returned HTTP %s: %s",
                    model,
                    resp.status_code,
                    resp.text[:240],
                )
                return None
            data = resp.json()
            text = (
                data.get("choices", [{}])[0]
                .get("message", {})
                .get("content", "")
                .strip()
            )
            if not text:
                logger.warning("Groq (%s) returned empty content", model)
            return text or None
    except Exception as exc:
        logger.warning(
            "Groq (%s) request failed: %s: %r", model, type(exc).__name__, exc
        )
        return None


async def _call_gemini_text(
    prompt: str,
    timeout: float | httpx.Timeout,
    max_tokens: int = 1024,
    system_instruction: str | None = None,
    model: str = GEMINI_FLASH_LITE_MODEL,
) -> str | None:
    settings = get_settings()
    if not settings.GEMINI_API_KEY or is_model_on_cooldown(model):
        return None
    body: dict[str, Any] = {
        "contents": [{"parts": [{"text": prompt}]}],
        "generationConfig": {
            "temperature": 0.2,
            "maxOutputTokens": max_tokens,
            "thinkingConfig": {"thinkingLevel": "minimal"},
        },
    }
    if system_instruction:
        body["systemInstruction"] = {"parts": [{"text": system_instruction}]}

    try:
        async with httpx.AsyncClient(timeout=timeout) as client:
            url = (
                "https://generativelanguage.googleapis.com/v1beta/models/"
                f"{model}:generateContent?key={settings.GEMINI_API_KEY}"
            )
            resp = await client.post(url, json=body)
            if resp.status_code == 429:
                mark_model_rate_limited(model, resp.headers.get("retry-after"))
                return None
            if resp.status_code != 200:
                logger.warning(
                    "Gemini (%s) returned HTTP %s: %s",
                    model,
                    resp.status_code,
                    resp.text[:240],
                )
                return None
            data = resp.json()
            text = (
                data.get("candidates", [{}])[0]
                .get("content", {})
                .get("parts", [{}])[0]
                .get("text", "")
                .strip()
            )
            if not text:
                logger.warning("Gemini (%s) returned empty content", model)
            return text or None
    except Exception as exc:
        logger.warning(
            "Gemini (%s) request failed: %s: %r", model, type(exc).__name__, exc
        )
        return None


async def _persist_and_broadcast_commentary(
    match_id: str,
    seq: int,
    commentary: str,
    factory,
) -> None:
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


async def generate_and_broadcast_commentary(
    ball_payload: dict[str, Any],
    force_llm: bool = False,
    session_factory=None,
    over_completed: bool = False,
    innings_completed: bool = False,
) -> str:
    """
    1. Immediately persist and broadcast the deterministic template commentary
       so delivery never blocks and the UI shows text instantly.
    2. Buffer deliveries per match and make ONE batched call to
       `gemini-3.1-flash-lite` at the end of each over (or innings),
       returning JSON `{ "<seq>": "<line>" }`.
    3. Validate each returned line against its own ball JSON, persist, and
       broadcast `"type": "commentary"` to replace the template in-place.
    Active-Listener Gate: only calls the LLM if clients are connected or force_llm=True.
    """
    factory = session_factory or db_mod.async_session_factory
    match_id = ball_payload["match_id"]
    seq = int(ball_payload["seq"])

    template = build_deterministic_commentary(ball_payload)
    await _persist_and_broadcast_commentary(match_id, seq, template, factory)

    slim_ball = {
        "seq": seq,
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
    _over_commentary_buffers[match_id].append(slim_ball)

    if not (over_completed or innings_completed):
        return template

    batch = _over_commentary_buffers.pop(match_id, [])
    if not batch:
        return template

    has_listeners = ws_hub.active_client_count(match_id) > 0
    settings = get_settings()
    if (
        not (has_listeners or force_llm)
        or not settings.GEMINI_API_KEY
        or is_model_on_cooldown(GEMINI_FLASH_LITE_MODEL)
    ):
        return template

    prompt = (
        "Write ONE crisp, exciting cricket broadcast commentary line (max 22 words) "
        "for EACH delivery in the JSON array below. Use ONLY the facts and numbers "
        "in each delivery's own JSON object. Do not invent numbers.\n"
        'Return ONLY a valid JSON object mapping each delivery "seq" (as a string key) '
        'to its commentary line string, e.g. {"101": "...", "102": "..."}.\n\n'
        f"Deliveries:\n{json.dumps(batch)}"
    )
    max_tokens = max(1024, len(batch) * 140)
    raw = await _call_gemini_text(
        prompt,
        timeout=httpx.Timeout(20.0, connect=5.0),
        max_tokens=max_tokens,
        model=GEMINI_FLASH_LITE_MODEL,
    )
    if not raw:
        return template

    parsed = _parse_json_object(raw)
    if parsed is None:
        logger.warning(
            "Batched commentary for match=%s returned malformed JSON: %s",
            match_id,
            raw[:240],
        )
        return template

    latest_line = template
    for b in batch:
        b_seq = int(b["seq"])
        candidate = parsed.get(str(b_seq))
        if candidate is None:
            candidate = parsed.get(b_seq)
        if not isinstance(candidate, str):
            continue
        cleaned = candidate.replace("\n", " ").strip()
        if not cleaned:
            continue
        if not verify_numbers_grounded(cleaned, b):
            logger.warning(
                "Rejected ungrounded batched commentary for match=%s seq=%s",
                match_id,
                b_seq,
            )
            continue
        await _persist_and_broadcast_commentary(match_id, b_seq, cleaned, factory)
        if b_seq == seq:
            latest_line = cleaned

    return latest_line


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
            "extras": 0,
            "fours": 0,
            "sixes": 0,
            "top_scorer": None,
            "top_wicket_taker": None,
            "most_expensive_over": None,
            "batters": {},
            "bowlers": {},
            "over_by_over": [],
            "recent_overs": [],
            "fall_of_wickets": [],
            "last_12_balls": [],
        }

    latest = balls[-1]
    runs = latest.total_runs
    wickets = latest.total_wickets
    legal_balls = latest.legal_balls

    batters: dict[str, dict[str, Any]] = defaultdict(
        lambda: {
            "runs": 0,
            "balls": 0,
            "fours": 0,
            "sixes": 0,
            "strike_rate": 0.0,
            "out": False,
            "dismissal": "not out",
        }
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
    over_totals: dict[int, dict[str, int]] = defaultdict(
        lambda: {"runs": 0, "wickets": 0, "fours": 0, "sixes": 0, "extras": 0}
    )
    fall_of_wickets: list[dict[str, Any]] = []
    fours = 0
    sixes = 0
    total_extras = 0

    for b in balls:
        total_extras += b.extras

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
            bat["out"] = True
            bat["dismissal"] = f"{b.wicket_type or 'out'} b {b.bowler}"
            fall_of_wickets.append(
                {
                    "wicket_number": b.total_wickets,
                    "score": f"{b.total_runs}/{b.total_wickets}",
                    "overs": format_overs(b.legal_balls),
                    "batter": b.batter,
                    "bowler": b.bowler,
                    "wicket_type": b.wicket_type or "out",
                }
            )

        ov = over_totals[b.over_number]
        ov["runs"] += b.runs_off_bat + b.extras
        ov["extras"] += b.extras
        if b.runs_off_bat == 4:
            ov["fours"] += 1
        elif b.runs_off_bat == 6:
            ov["sixes"] += 1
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
            "strike_rate": top_scorer_item[1]["strike_rate"],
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
            "overs": top_bowler_item[1]["overs"],
            "economy": top_bowler_item[1]["economy"],
        }
        if top_bowler_item
        else None
    )

    over_by_over = [
        {
            "over_number": ov_num,
            "display_over": ov_num + 1,
            "runs": ov_data["runs"],
            "wickets": ov_data["wickets"],
            "fours": ov_data["fours"],
            "sixes": ov_data["sixes"],
            "extras": ov_data["extras"],
        }
        for ov_num, ov_data in sorted(over_totals.items())
    ]

    most_expensive = (
        max(over_by_over, key=lambda o: (o["runs"], -o["wickets"]), default=None)
    )

    last_12_balls = [
        {
            "over": f"{b.over_number}.{b.ball_in_over}",
            "batter": b.batter,
            "bowler": b.bowler,
            "runs_off_bat": b.runs_off_bat,
            "extras": b.extras,
            "extra_type": b.extra_type,
            "is_wicket": b.is_wicket,
            "wicket_type": b.wicket_type,
            "score": f"{b.total_runs}/{b.total_wickets}",
        }
        for b in balls[-12:]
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
        "extras": total_extras,
        "fours": fours,
        "sixes": sixes,
        "top_scorer": top_scorer,
        "top_wicket_taker": top_wicket_taker,
        "most_expensive_over": most_expensive,
        "batters": dict(batters),
        "bowlers": dict(bowlers),
        "over_by_over": over_by_over,
        "recent_overs": over_by_over[-5:],
        "fall_of_wickets": fall_of_wickets,
        "last_12_balls": last_12_balls,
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

    if match.current_innings == 2:
        first_res = await db.execute(
            select(Ball)
            .where(
                Ball.match_id == match_id,
                Ball.match_cycle == match.current_cycle,
                Ball.innings == 1,
            )
            .order_by(Ball.seq.asc())
        )
        first = _compute_stats_from_balls(
            list(first_res.scalars().all()), match.current_cycle, 1
        )
        innings_stats["first_innings"] = {
            k: first[k] for k in ("score", "runs", "overs", "batters", "bowlers")
        }
        if balls:
            target = first["runs"] + 1
            left = max(0, 120 - innings_stats["legal_balls"])
            needed = max(0, target - innings_stats["runs"])
            innings_stats["chase"] = {
                "target": target,
                "runs_needed": needed,
                "balls_remaining": left,
                "required_run_rate": round(needed * 6 / left, 2) if left else 0.0,
            }
    innings_stats["match_id"] = match.id
    innings_stats["title"] = match.title
    innings_stats["team_a"] = match.team_a
    innings_stats["team_b"] = match.team_b
    return innings_stats


def _is_clearly_out_of_scope(question: str) -> bool:
    q = (question or "").strip()
    if not q:
        return True
    return bool(_UNSUPPORTED_RE.search(q))


_FIRST_NAMES = {
    "rohit": "sharma", "yashasvi": "jaiswal", "virat": "kohli", "suryakumar": "yadav",
    "rishabh": "pant", "hardik": "pandya", "ravindra": "jadeja", "axar": "patel",
    "jasprit": "bumrah", "arshdeep": "singh", "siraj": "siraj", "kuldeep": "k. yadav",
    "travis": "head", "mitchell marsh": "marsh", "steve": "smith", "glenn": "maxwell",
    "marcus": "stoinis", "pat": "cummins", "mitchell starc": "starc", "adam": "zampa",
    "josh": "hazlewood",
}


def _match_player_in_roster(
    question_lower: str, names: list[str]
) -> str | None:
    for first, last in _FIRST_NAMES.items():
        if re.search(r"\b" + first + r"\b", question_lower):
            question_lower += " " + last
    for name in names:
        n_low = name.lower()
        if re.search(r"\b" + re.escape(n_low) + r"\b", question_lower):
            return name
        parts = [p.strip(".") for p in n_low.split() if len(p.strip(".")) >= 3]
        for surname in parts:
            if re.search(r"\b" + re.escape(surname) + r"\b", question_lower):
                return name
    return None


def _mentions_external_player(question_lower: str, stats: dict[str, Any]) -> bool:
    active_names = {
        n.lower()
        for n in (
            list((stats.get("batters") or {}).keys())
            + list((stats.get("bowlers") or {}).keys())
        )
    }
    for ext in _KNOWN_EXTERNAL_PLAYERS:
        ext_low = ext.lower()
        if re.search(r"\b" + re.escape(ext_low) + r"\b", question_lower):
            # Allow if somehow played in this match (e.g. custom admin /simulate)
            surname = ext_low.split()[-1].strip(".")
            if any(surname in an for an in active_names):
                continue
            return True
    return False


def _format_refusal(language: LanguageCode) -> str:
    return _REFUSAL_MESSAGES.get(language, _REFUSAL_MESSAGES["en"])


def _format_unknown_player(language: LanguageCode) -> str:
    return _UNKNOWN_PLAYER_REFUSALS.get(language, _UNKNOWN_PLAYER_REFUSALS["en"])


def _answer_single_batter(
    name: str, b: dict[str, Any], q: str, language: LanguageCode
) -> str:
    if any(k in q for k in ("six", "6s")):
        if language == "hi":
            return f"{name} ने अब तक {b['sixes']} छक्के लगाए हैं ({b['runs']} रन, {b['balls']} गेंद)।"
        if language == "hinglish":
            return f"{name} ne ab tak {b['sixes']} sixes maare hain ({b['runs']} runs off {b['balls']} balls)."
        return f"{name} has hit {b['sixes']} six(es) so far ({b['runs']} runs off {b['balls']} balls)."
    if any(k in q for k in ("four", "4s")):
        if language == "hi":
            return f"{name} ने अब तक {b['fours']} चौके लगाए हैं ({b['runs']} रन, {b['balls']} गेंद)।"
        if language == "hinglish":
            return f"{name} ne ab tak {b['fours']} fours maare hain ({b['runs']} runs off {b['balls']} balls)."
        return f"{name} has hit {b['fours']} four(s) so far ({b['runs']} runs off {b['balls']} balls)."
    if language == "hi":
        return (
            f"{name}: {b['runs']} रन ({b['balls']} गेंद, {b['fours']} चौके, {b['sixes']} छक्के, "
            f"SR {b['strike_rate']}, {b['dismissal']})।"
        )
    if language == "hinglish":
        return (
            f"{name}: {b['runs']} runs ({b['balls']} balls, {b['fours']} fours, {b['sixes']} sixes, "
            f"SR {b['strike_rate']}, {b['dismissal']})."
        )
    return (
        f"{name} has scored {b['runs']} runs off {b['balls']} balls "
        f"({b['fours']} fours, {b['sixes']} sixes, SR {b['strike_rate']}, {b['dismissal']})."
    )


def _answer_single_bowler(
    name: str, bw: dict[str, Any], q: str, language: LanguageCode
) -> str:
    if "economy" in q:
        return f"{name}'s economy rate is {bw['economy']} ({bw['runs_conceded']} runs in {bw['overs']} overs, {bw['wickets']} wicket(s))."
    if "wicket" in q:
        return f"{name} has taken {bw['wickets']} wicket(s) for {bw['runs_conceded']} runs in {bw['overs']} overs."
    if language == "hi":
        return f"{name}: {bw['overs']} ओवर, {bw['runs_conceded']} रन, {bw['wickets']} विकेट (इकोनॉमी {bw['economy']})।"
    if language == "hinglish":
        return f"{name}: {bw['overs']} overs, {bw['runs_conceded']} runs, {bw['wickets']} wickets (economy {bw['economy']})."
    return (
        f"{name} has bowled {bw['overs']} overs, conceding {bw['runs_conceded']} runs "
        f"for {bw['wickets']} wicket(s) (economy {bw['economy']})."
    )


def build_deterministic_analyst_answer(
    question: str, stats: dict[str, Any], language: LanguageCode = "en"
) -> str:
    q = (question or "").strip().lower()
    if _is_clearly_out_of_scope(q):
        return _format_refusal(language)

    if _mentions_external_player(q, stats):
        return _format_unknown_player(language)

    if stats.get("total_deliveries", 0) == 0:
        if language == "hi":
            return "अभी इस पारी में कोई गेंद नहीं फेंकी गई है। स्कोर 0/0 (0.0 ओवर) है।"
        if language == "hinglish":
            return "Abhi is innings mein koi ball nahi hui hai. Score 0/0 (0.0 overs) hai."
        return "No deliveries have been bowled yet in the current innings. Score is 0/0 (0.0 overs)."

    # Chase questions
    if any(k in q for k in ("target", "needed", "need to win", "required")):
        c = stats.get("chase")
        if not c:
            return _format_refusal(language)
        return (
            f"Target is {c['target']}: {c['runs_needed']} runs needed off "
            f"{c['balls_remaining']} balls (required run rate {c['required_run_rate']})."
        )

    # Compare top 2 batters / strike rate comparison
    if "compare" in q or ("strike rate" in q and ("top" in q or "2" in q or "two" in q)):
        batters = stats.get("batters") or {}
        ranked = sorted(
            batters.items(),
            key=lambda kv: (kv[1]["runs"], kv[1]["strike_rate"]),
            reverse=True,
        )
        if len(ranked) >= 2:
            (n1, b1), (n2, b2) = ranked[0], ranked[1]
            if language == "hi":
                return (
                    f"{n1} ने {b1['runs']} रन ({b1['balls']} गेंद, SR {b1['strike_rate']}) बनाए हैं, "
                    f"जबकि {n2} ने {b2['runs']} रन ({b2['balls']} गेंद, SR {b2['strike_rate']}) बनाए हैं।"
                )
            if language == "hinglish":
                return (
                    f"{n1} ne {b1['runs']} runs ({b1['balls']} balls, SR {b1['strike_rate']}) banaye hain, "
                    f"jabki {n2} ne {b2['runs']} runs ({b2['balls']} balls, SR {b2['strike_rate']}) banaye hain."
                )
            return (
                f"{n1} leads with {b1['runs']} off {b1['balls']} balls (SR {b1['strike_rate']}), "
                f"compared to {n2} with {b2['runs']} off {b2['balls']} balls (SR {b2['strike_rate']})."
            )

    # Single-player stat queries (before team-wide totals!)
    batters = stats.get("batters") or {}
    bowlers = stats.get("bowlers") or {}
    matched_batter = _match_player_in_roster(q, list(batters.keys()))
    if matched_batter and matched_batter in batters:
        return _answer_single_batter(matched_batter, batters[matched_batter], q, language)
    matched_bowler = _match_player_in_roster(q, list(bowlers.keys()))
    if matched_bowler and matched_bowler in bowlers:
        return _answer_single_bowler(matched_bowler, bowlers[matched_bowler], q, language)

    first = stats.get("first_innings") or {}
    for key, render in (("batters", _answer_single_batter), ("bowlers", _answer_single_bowler)):
        table = first.get(key) or {}
        name = _match_player_in_roster(q, list(table.keys()))
        if name:
            return render(name, table[name], q, language)

    # A named subject that is not a team and matched no player: refuse
    subject = re.search(
        r"(?:has|did|have)\s+([a-z. ]+?)\s+(?:scored|score|hit|taken|take|made)\b", q
    )
    if subject and not re.search(
        r"\b(?:india|ind|australia|aus|team|they|we|batting|side)\b", subject.group(1)
    ):
        return _format_unknown_player(language)
    if first and re.search(r"\b(?:india|ind)\b", q):
        return f"IND scored {first['score']} in {first['overs']} overs."

    # Average / scoring rate per over or per wicket
    if "average" in q:
        wkts = stats["wickets"]
        avg_per_wkt = round(stats["runs"] / wkts, 2) if wkts > 0 else stats["runs"]
        return (
            f"The team average is {avg_per_wkt} runs per wicket "
            f"(score {stats['runs']}/{wkts}, run rate {stats['run_rate']} per over)."
        )

    # Expensive over
    if any(k in q for k in ("expensive", "costliest", "most runs in an over", "biggest over")):
        exp = stats.get("most_expensive_over")
        if not exp:
            return _format_refusal(language)
        if language == "hi":
            return (
                f"सबसे महंगा ओवर ओवर {exp['display_over']} रहा, "
                f"जिसमें {exp['runs']} रन बने और {exp['wickets']} विकेट गिरे।"
            )
        if language == "hinglish":
            return (
                f"Sabse mehenga over Over {exp['display_over']} raha — "
                f"isme {exp['runs']} runs aaye aur {exp['wickets']} wickets gire."
            )
        return (
            f"Over {exp['display_over']} has been the most expensive so far, "
            f"conceding {exp['runs']} runs with {exp['wickets']} wicket(s)."
        )

    # Boundaries in last 3 overs / total boundaries
    if any(k in q for k in ("boundar", "four", "six", "4s", "6s")):
        if "last 3" in q or "last three" in q or "recent" in q:
            last_3 = (stats.get("over_by_over") or [])[-3:]
            f4 = sum(o["fours"] for o in last_3)
            s6 = sum(o["sixes"] for o in last_3)
            total_b = f4 + s6
            if language == "hi":
                return f"पिछले {len(last_3)} ओवर में कुल {total_b} बाउंड्री लगी हैं ({f4} चौके, {s6} छक्के)।"
            if language == "hinglish":
                return f"Last {len(last_3)} overs mein total {total_b} boundaries lagi hain ({f4} fours, {s6} sixes)."
            return (
                f"There have been {total_b} boundaries in the last {len(last_3)} over(s): "
                f"{f4} fours and {s6} sixes."
            )
        f4, s6 = stats["fours"], stats["sixes"]
        if language == "hi":
            return f"अब तक कुल {f4 + s6} बाउंड्री लगी हैं ({f4} चौके और {s6} छक्के)।"
        if language == "hinglish":
            return f"Ab tak total {f4 + s6} boundaries lagi hain ({f4} fours aur {s6} sixes)."
        return f"The innings features {f4 + s6} total boundaries so far: {f4} fours and {s6} sixes."

    # Fall of wickets
    if "fall of wicket" in q or "fow" in q:
        fow = stats.get("fall_of_wickets") or []
        if not fow:
            return "No wickets have fallen yet in the current innings."
        parts = [f"{w['score']} ({w['batter']}, {w['overs']})" for w in fow]
        return "Fall of wickets: " + ", ".join(parts) + "."

    # Top scorer
    if any(
        k in q
        for k in ("top scorer", "highest scorer", "most runs", "leading scorer", "best batter", "who scored")
    ):
        top = stats.get("top_scorer")
        if not top:
            return "No batting data is available yet."
        if language == "hi":
            return (
                f"{top['name']} शीर्ष स्कोरर हैं — {top['runs']} रन "
                f"({top['balls']} गेंद, स्ट्राइक रेट {top['strike_rate']})।"
            )
        if language == "hinglish":
            return (
                f"{top['name']} top scorer hain — {top['runs']} runs "
                f"({top['balls']} balls, SR {top['strike_rate']})."
            )
        return (
            f"{top['name']} is the top scorer with {top['runs']} runs off {top['balls']} balls "
            f"(SR {top['strike_rate']})."
        )

    # Bowler stats / most wickets
    if any(
        k in q
        for k in ("bowler", "most wickets", "leading wicket", "best bowling", "economy", "wicket taker")
    ):
        top_b = stats.get("top_wicket_taker")
        if not top_b:
            return "No bowling data is available yet."
        if language == "hi":
            return (
                f"{top_b['name']} गेंदबाज़ी में आगे हैं: {top_b['overs']} ओवर में "
                f"{top_b['runs_conceded']} रन देकर {top_b['wickets']} विकेट (इकोनॉमी {top_b['economy']})।"
            )
        if language == "hinglish":
            return (
                f"{top_b['name']} bowling mein lead kar rahe hain: {top_b['wickets']} wickets "
                f"for {top_b['runs_conceded']} runs in {top_b['overs']} overs (economy {top_b['economy']})."
            )
        return (
            f"{top_b['name']} leads the bowling with {top_b['wickets']} wickets "
            f"for {top_b['runs_conceded']} runs in {top_b['overs']} overs "
            f"(economy {top_b['economy']})."
        )

    # Run rate
    if any(k in q for k in ("run rate", "rpo", "scoring rate", "crr")):
        if language == "hi":
            return (
                f"वर्तमान रन रेट {stats['run_rate']} है। स्कोर {stats['runs']}/{stats['wickets']} ({stats['overs']} ओवर)।"
            )
        if language == "hinglish":
            return (
                f"Current run rate {stats['run_rate']} hai — score {stats['runs']}/{stats['wickets']} ({stats['overs']} overs)."
            )
        return (
            f"The current run rate is {stats['run_rate']} "
            f"with a score of {stats['runs']}/{stats['wickets']} in {stats['overs']} overs."
        )

    # Wickets
    if "wicket" in q:
        if language == "hi":
            return f"अब तक {stats['wickets']} विकेट गिरे हैं। स्कोर {stats['runs']}/{stats['wickets']} ({stats['overs']} ओवर)।"
        if language == "hinglish":
            return f"Ab tak {stats['wickets']} wickets gire hain — score {stats['runs']}/{stats['wickets']} ({stats['overs']} overs)."
        return (
            f"{stats['wickets']} wickets have fallen so far, "
            f"with the score at {stats['runs']}/{stats['wickets']} ({stats['overs']} overs)."
        )

    # Over summary
    if "over" in q:
        recent = stats.get("recent_overs") or []
        if not recent:
            return "No overs have been recorded yet."
        parts = [
            f"Over {o['display_over']}: {o['runs']} runs, {o['wickets']} wkts"
            for o in recent[-3:]
        ]
        return "Recent overs — " + "; ".join(parts) + "."

    # Current score / status
    if any(k in q for k in ("score", "runs", "total", "status", "summary", "extras")):
        if language == "hi":
            return (
                f"वर्तमान स्कोर {stats['runs']}/{stats['wickets']} ({stats['overs']} ओवर, "
                f"रन रेट {stats['run_rate']}, एक्स्ट्रा {stats['extras']})।"
            )
        if language == "hinglish":
            return (
                f"Score hai {stats['runs']}/{stats['wickets']} ({stats['overs']} overs, "
                f"RR {stats['run_rate']}, extras {stats['extras']})."
            )
        return (
            f"Score is {stats['runs']}/{stats['wickets']} in {stats['overs']} overs "
            f"(run rate {stats['run_rate']}, extras {stats['extras']})."
        )

    return _format_refusal(language)


async def answer_match_question(
    db: AsyncSession,
    match_id: str,
    question: str,
    language: LanguageCode = "en",
) -> dict[str, Any]:
    lang: LanguageCode = language if language in ("en", "hinglish", "hi") else "en"
    stats = await compute_match_stats(db, match_id)
    q_low = (question or "").strip().lower()

    if _is_clearly_out_of_scope(question):
        return {
            "answer": _format_refusal(lang),
            "grounded": True,
            "language": lang,
        }

    if _mentions_external_player(q_low, stats):
        return {
            "answer": _format_unknown_player(lang),
            "grounded": True,
            "language": lang,
        }

    fallback_answer = build_deterministic_analyst_answer(question, stats, language=lang)
    settings = get_settings()
    if not (settings.GEMINI_API_KEY or settings.GROQ_API_KEY):
        return {
            "answer": fallback_answer,
            "grounded": True,
            "language": lang,
        }

    system_instruction = (
        "You are Krikbuzz Live's Grounded Match Analyst. "
        "Answer ONLY using the provided JSON match snapshot. "
        "You may answer comparative, tactical, and analytical questions (such as most expensive over, "
        "strike rate comparisons, boundaries in recent overs, fall of wickets, averages, single-player stats) "
        "strictly from the data. "
        "Do NOT use outside knowledge, player biographies, weather, past tournaments, or trivia. "
        "If the user asks about a player not present in the match snapshot, say that player is not in the current match. "
        "If the question cannot be answered from the match snapshot, clearly refuse and state that "
        "the current match data does not contain that information. "
        "Never invent numbers. Reply in 2 to 4 sharp sentences. "
        f"{_LANGUAGE_INSTRUCTIONS[lang]}"
    )

    prompt = (
        f"Question: {question}\n\n"
        f"Match Snapshot JSON:\n{json.dumps(stats)}"
    )

    # Ask routing: Groq openai/gpt-oss-120b primary -> Gemini 3.1 Flash-Lite fallback
    candidate = await _call_groq_text(
        f"{system_instruction}\n\n{prompt}",
        timeout=4.5,
        max_completion_tokens=600,
        model=GROQ_ANALYST_MODEL,
    )
    if candidate is None:
        candidate = await _call_gemini_text(
            prompt,
            timeout=4.5,
            max_tokens=512,
            system_instruction=system_instruction,
            model=GEMINI_FLASH_LITE_MODEL,
        )

    if candidate and verify_numbers_grounded(candidate, stats):
        return {
            "answer": candidate.strip(),
            "grounded": True,
            "language": lang,
        }

    return {
        "answer": fallback_answer,
        "grounded": True,
        "language": lang,
    }


def _build_deterministic_innings_summary(stats: dict[str, Any]) -> list[str]:
    highlights = [
        f"Final innings score: {stats['runs']}/{stats['wickets']} in {stats['overs']} overs (RR {stats['run_rate']})."
    ]
    top_s = stats.get("top_scorer")
    if top_s:
        highlights.append(
            f"Top scorer: {top_s['name']} with {top_s['runs']} off {top_s['balls']} balls (SR {top_s['strike_rate']})."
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
        candidate = await _call_groq_text(
            prompt,
            timeout=3.5,
            max_completion_tokens=600,
            model=GROQ_ANALYST_MODEL,
        )
        if candidate is None:
            candidate = await _call_gemini_text(
                prompt,
                timeout=4.0,
                max_tokens=512,
                model=GEMINI_FLASH_LITE_MODEL,
            )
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
