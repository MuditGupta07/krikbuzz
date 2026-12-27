import asyncio
import logging
import random
from collections import defaultdict
from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app import db as db_mod
from app.config import get_settings
from app.engines.ai_service import (
    generate_and_broadcast_commentary,
    generate_and_broadcast_innings_summary,
)
from app.engines.predictions import get_leaderboard, score_completed_over
from app.engines.scorecard import (
    MAX_LEGAL_BALLS,
    DeliveryInput,
    InningsState,
    apply_delivery,
    compute_crease_state,
    compute_next_over,
    compute_run_rate,
    format_overs,
)
from app.engines.ws_hub import ws_hub
from app.models import Ball, Match

logger = logging.getLogger("krikbuzz.simulator")

_match_locks: dict[str, asyncio.Lock] = defaultdict(asyncio.Lock)
_background_tasks: set[asyncio.Task] = set()
# Current-innings rows kept in memory: (match_id, cycle, innings) -> (last_seq, balls)
_innings_cache: dict[tuple[str, int, int], tuple[int, list]] = {}


async def _load_innings(db: AsyncSession, match: Match, cycle: int, innings: int) -> list:
    key = (match.id, cycle, innings)
    hit = _innings_cache.get(key)
    if hit and hit[0] == match.last_seq:
        return hit[1]
    res = await db.execute(
        select(Ball)
        .where(Ball.match_id == match.id, Ball.match_cycle == cycle, Ball.innings == innings)
        .order_by(Ball.seq.asc())
    )
    balls = list(res.scalars().all())
    _innings_cache.clear()  # only one live innings matters (single demo match)
    _innings_cache[key] = (match.last_seq, balls)
    return balls


def _track_task(coro) -> asyncio.Task:
    task = asyncio.create_task(coro)
    _background_tasks.add(task)
    task.add_done_callback(_background_tasks.discard)
    return task


async def drain_background_tasks() -> None:
    pending = list(_background_tasks)
    if not pending:
        return
    for task in pending:
        task.cancel()
    await asyncio.gather(*pending, return_exceptions=True)
    _background_tasks.clear()


LINEUP_IND = [
    "R. Sharma",
    "Y. Jaiswal",
    "V. Kohli",
    "S. Yadav",
    "R. Pant",
    "H. Pandya",
    "R. Jadeja",
    "A. Patel",
    "J. Bumrah",
    "A. Singh",
    "M. Siraj",
]
LINEUP_AUS = [
    "T. Head",
    "M. Marsh",
    "S. Smith",
    "G. Maxwell",
    "M. Stoinis",
    "T. David",
    "M. Wade",
    "P. Cummins",
    "M. Starc",
    "A. Zampa",
    "J. Hazlewood",
]
BOWLERS_AUS = ["M. Starc", "P. Cummins", "J. Hazlewood", "A. Zampa", "G. Maxwell"]
BOWLERS_IND = ["J. Bumrah", "M. Siraj", "A. Singh", "K. Yadav", "A. Patel"]

# Backwards-compatible aliases
BATTERS_IND = LINEUP_IND[:6]
BATTERS_AUS = LINEUP_AUS[:6]

MAX_DEMO_BALLS = 20_000


def get_lineup_for_innings(innings: int) -> list[str]:
    return LINEUP_IND if innings == 1 else LINEUP_AUS


def get_bowlers_for_innings(innings: int) -> list[str]:
    return BOWLERS_AUS if innings == 1 else BOWLERS_IND


def get_match_lock(match_id: str) -> asyncio.Lock:
    return _match_locks[match_id]


def ball_to_dict(ball: Ball) -> dict:
    return {
        "type": "ball",
        "id": ball.id,
        "match_id": ball.match_id,
        "seq": ball.seq,
        "match_cycle": ball.match_cycle,
        "innings": ball.innings,
        "over_number": ball.over_number,
        "ball_in_over": ball.ball_in_over,
        "batter": ball.batter,
        "bowler": ball.bowler,
        "runs_off_bat": ball.runs_off_bat,
        "extras": ball.extras,
        "extra_type": ball.extra_type,
        "is_legal": ball.is_legal,
        "is_wicket": ball.is_wicket,
        "wicket_type": ball.wicket_type,
        "total_runs": ball.total_runs,
        "total_wickets": ball.total_wickets,
        "legal_balls": ball.legal_balls,
        "overs": format_overs(ball.legal_balls),
        "run_rate": compute_run_rate(ball.total_runs, ball.legal_balls),
        "nextOver": compute_next_over(ball.legal_balls),
        "commentary": ball.commentary,
        "created_at": ball.created_at.isoformat() if ball.created_at else "",
    }


def _generate_random_delivery(
    innings: int, legal_balls: int, striker: str
) -> DeliveryInput:
    bowlers = get_bowlers_for_innings(innings)
    bowler = bowlers[(legal_balls // 6) % len(bowlers)]
    batter = striker or get_lineup_for_innings(innings)[0]

    roll = random.random()
    if roll < 0.30:
        return DeliveryInput(batter=batter, bowler=bowler, runs_off_bat=0)
    if roll < 0.62:
        return DeliveryInput(batter=batter, bowler=bowler, runs_off_bat=1)
    if roll < 0.74:
        return DeliveryInput(batter=batter, bowler=bowler, runs_off_bat=2)
    if roll < 0.87:
        return DeliveryInput(batter=batter, bowler=bowler, runs_off_bat=4)
    if roll < 0.93:
        return DeliveryInput(batter=batter, bowler=bowler, runs_off_bat=6)
    if roll < 0.96:
        return DeliveryInput(
            batter=batter, bowler=bowler, runs_off_bat=0, extras=1, extra_type="wide"
        )
    if roll < 0.98:
        return DeliveryInput(
            batter=batter, bowler=bowler, runs_off_bat=1, extras=1, extra_type="noball"
        )
    return DeliveryInput(
        batter=batter,
        bowler=bowler,
        runs_off_bat=0,
        is_wicket=True,
        wicket_type=random.choice(["caught", "bowled", "lbw"]),
    )


async def _get_innings_one_total(
    db: AsyncSession, match_id: str, match_cycle: int
) -> int | None:
    res = await db.execute(
        select(Ball.total_runs)
        .where(
            Ball.match_id == match_id,
            Ball.match_cycle == match_cycle,
            Ball.innings == 1,
        )
        .order_by(Ball.seq.desc())
        .limit(1)
    )
    val = res.scalar_one_or_none()
    return int(val) if val is not None else None


async def build_full_scorecard(
    db: AsyncSession,
    match: Match,
    innings_override: int | None = None,
    cycle_override: int | None = None,
) -> dict:
    innings = innings_override if innings_override is not None else match.current_innings
    cycle = cycle_override if cycle_override is not None else match.current_cycle
    balls = await _load_innings(db, match, cycle, innings)
    lineup = get_lineup_for_innings(innings)
    crease = compute_crease_state(balls, lineup)

    runs = balls[-1].total_runs if balls else 0
    wickets = balls[-1].total_wickets if balls else 0
    legal_balls = balls[-1].legal_balls if balls else 0
    extras_total = sum(b.extras for b in balls)

    bat_map: dict[str, dict] = {}
    bat_order: list[str] = []
    bowl_map: dict[str, dict] = {}
    bowl_order: list[str] = []

    def _ensure_batter(name: str) -> dict:
        if name not in bat_map:
            bat_map[name] = {
                "name": name,
                "runs": 0,
                "balls": 0,
                "fours": 0,
                "sixes": 0,
                "sr": 0.0,
                "is_out": False,
                "is_striker": False,
                "is_non_striker": False,
                "dismissal_text": "not out",
            }
            bat_order.append(name)
        return bat_map[name]

    def _ensure_bowler(name: str) -> dict:
        if name not in bowl_map:
            bowl_map[name] = {
                "name": name,
                "legal_balls": 0,
                "overs": "0.0",
                "runs": 0,
                "wickets": 0,
                "economy": 0.0,
                "is_current": False,
            }
            bowl_order.append(name)
        return bowl_map[name]

    for b in balls:
        bs = _ensure_batter(b.batter)
        bs["runs"] += b.runs_off_bat
        if b.extra_type != "wide":
            bs["balls"] += 1
        if b.runs_off_bat == 4:
            bs["fours"] += 1
        elif b.runs_off_bat == 6:
            bs["sixes"] += 1
        if b.is_wicket:
            bs["is_out"] = True
            bs["dismissal_text"] = f"{b.wicket_type or 'out'} b {b.bowler}"

        bw = _ensure_bowler(b.bowler)
        conceded = b.runs_off_bat + (
            b.extras if b.extra_type not in ("bye", "legbye") else 0
        )
        bw["runs"] += conceded
        if b.is_legal:
            bw["legal_balls"] += 1
        if b.is_wicket:
            bw["wickets"] += 1

    # Ensure active crease batters appear even before facing their first ball
    if crease.striker:
        _ensure_batter(crease.striker)
    if crease.non_striker:
        _ensure_batter(crease.non_striker)

    batters_list: list[dict] = []
    striker_summary: dict | None = None
    non_striker_summary: dict | None = None
    for name in bat_order:
        bs = bat_map[name]
        bs["sr"] = round((bs["runs"] * 100) / bs["balls"], 2) if bs["balls"] else 0.0
        bs["is_striker"] = bool(crease.striker and name == crease.striker and not bs["is_out"])
        bs["is_non_striker"] = bool(
            crease.non_striker and name == crease.non_striker and not bs["is_out"]
        )
        if bs["is_striker"]:
            bs["dismissal_text"] = "batting"
            striker_summary = {
                "name": bs["name"],
                "runs": bs["runs"],
                "balls": bs["balls"],
                "fours": bs["fours"],
                "sixes": bs["sixes"],
                "sr": bs["sr"],
            }
        elif bs["is_non_striker"]:
            bs["dismissal_text"] = "not out"
            non_striker_summary = {
                "name": bs["name"],
                "runs": bs["runs"],
                "balls": bs["balls"],
                "fours": bs["fours"],
                "sixes": bs["sixes"],
                "sr": bs["sr"],
            }
        batters_list.append(bs)

    current_bowler_name = balls[-1].bowler if balls else get_bowlers_for_innings(innings)[0]
    bowlers_list: list[dict] = []
    current_bowler_summary: dict | None = None
    for name in bowl_order:
        bw = bowl_map[name]
        bw["overs"] = format_overs(bw["legal_balls"])
        bw["economy"] = compute_run_rate(bw["runs"], bw["legal_balls"])
        bw["is_current"] = name == current_bowler_name
        clean = {
            "name": bw["name"],
            "overs": bw["overs"],
            "runs": bw["runs"],
            "wickets": bw["wickets"],
            "economy": bw["economy"],
            "is_current": bw["is_current"],
        }
        bowlers_list.append(clean)
        if clean["is_current"]:
            current_bowler_summary = clean

    if current_bowler_summary is None:
        current_bowler_summary = {
            "name": current_bowler_name,
            "overs": "0.0",
            "runs": 0,
            "wickets": 0,
            "economy": 0.0,
            "is_current": True,
        }

    balls_remaining = max(0, MAX_LEGAL_BALLS - legal_balls)
    overs_remaining = format_overs(balls_remaining)

    target: int | None = None
    runs_needed: int | None = None
    required_run_rate: float | None = None
    match_result: str | None = None

    if innings == 2:
        inn1_total = await _get_innings_one_total(db, match.id, cycle)
        if inn1_total is not None:
            target = inn1_total + 1
            runs_needed = max(0, target - runs)
            if balls_remaining > 0 and runs_needed > 0:
                required_run_rate = round((runs_needed * 6) / balls_remaining, 2)
            if runs_needed == 0:
                match_result = f"{match.team_b} won by {10 - wickets} wickets"
            elif balls_remaining == 0 or wickets >= 10:
                margin = inn1_total - runs
                match_result = f"{match.team_a} won by {margin} runs" if margin else "Match tied"

    yet_to_bat = [
        name for name in lineup if name not in bat_map
    ]

    return {
        "match_id": match.id,
        "title": match.title,
        "team_a": match.team_a,
        "team_b": match.team_b,
        "match_cycle": cycle,
        "innings": innings,
        "runs": runs,
        "wickets": wickets,
        "legal_balls": legal_balls,
        "overs": format_overs(legal_balls),
        "run_rate": compute_run_rate(runs, legal_balls),
        "nextOver": compute_next_over(legal_balls),
        "extras": extras_total,
        "overs_remaining": overs_remaining,
        "balls_remaining": balls_remaining,
        "target": target,
        "runs_needed": runs_needed,
        "required_run_rate": required_run_rate,
        "match_result": match_result,
        "striker": striker_summary,
        "non_striker": non_striker_summary,
        "current_bowler": current_bowler_summary,
        "batters": batters_list,
        "yet_to_bat": yet_to_bat,
        "bowlers": bowlers_list,
    }


async def _prune_old_demo_cycles(db: AsyncSession, match_id: str, current_cycle: int) -> None:
    if match_id != "demo" or current_cycle <= 2:
        return
    count_res = await db.execute(
        select(func.count(Ball.id)).where(Ball.match_id == match_id)
    )
    total = count_res.scalar_one() or 0
    if total <= MAX_DEMO_BALLS:
        return

    oldest_res = await db.execute(
        select(func.min(Ball.match_cycle)).where(Ball.match_id == match_id)
    )
    oldest_cycle = oldest_res.scalar_one()
    if oldest_cycle is not None and oldest_cycle < current_cycle - 1:
        await db.execute(
            delete(Ball).where(
                Ball.match_id == match_id,
                Ball.match_cycle == oldest_cycle,
            )
        )


async def publish_ball(
    match_id: str,
    ball_input: DeliveryInput | None = None,
    session_factory=None,
    force_commentary_llm: bool = False,
) -> dict:
    """
    Single locked ball publisher for both simulator and admin /simulate.
    Guarantees strictly monotonic seq per match, accurate crease tracking,
    and Innings 2 target chase termination.
    """
    factory = session_factory or db_mod.async_session_factory
    lock = get_match_lock(match_id)
    leaderboard_payload: dict | None = None
    scorecard_payload: dict | None = None
    completed_innings_info: tuple[int, int] | None = None

    async with lock:
        async with factory() as db:
            match_res = await db.execute(select(Match).where(Match.id == match_id))
            match = match_res.scalar_one_or_none()
            if match is None:
                raise ValueError(f"Match '{match_id}' not found")

            innings_balls = await _load_innings(
                db, match, match.current_cycle, match.current_innings
            )
            last_ball = innings_balls[-1] if innings_balls else None

            target_inn1: int | None = None
            if match.current_innings == 2:
                target_inn1 = await _get_innings_one_total(
                    db, match_id, match.current_cycle
                )

            if last_ball is not None:
                state = InningsState(
                    match_cycle=match.current_cycle,
                    innings=match.current_innings,
                    runs=last_ball.total_runs,
                    wickets=last_ball.total_wickets,
                    legal_balls=last_ball.legal_balls,
                    target=target_inn1,
                )
            else:
                state = InningsState(
                    match_cycle=match.current_cycle,
                    innings=match.current_innings,
                    runs=0,
                    wickets=0,
                    legal_balls=0,
                    target=target_inn1,
                )

            crease = compute_crease_state(
                innings_balls, get_lineup_for_innings(state.innings)
            )
            delivery = ball_input or _generate_random_delivery(
                state.innings, state.legal_balls, crease.striker
            )
            result = apply_delivery(state, delivery)

            next_seq = match.last_seq + 1
            ball = Ball(
                match_id=match_id,
                seq=next_seq,
                match_cycle=state.match_cycle,
                innings=state.innings,
                over_number=result.over_number,
                ball_in_over=result.ball_in_over,
                batter=delivery.batter,
                bowler=delivery.bowler,
                runs_off_bat=result.runs_off_bat,
                extras=result.extras,
                extra_type=result.extra_type,
                is_legal=result.is_legal,
                is_wicket=result.is_wicket,
                wicket_type=result.wicket_type,
                total_runs=result.total_runs,
                total_wickets=result.total_wickets,
                legal_balls=result.legal_balls,
                commentary=None,
            )
            db.add(ball)
            await db.flush()

            # Compute match result cleanly when Innings 2 concludes
            match_result: str | None = None
            if result.innings_completed and state.innings == 2:
                if target_inn1 is not None:
                    if result.total_runs > target_inn1:
                        wkts_left = max(0, 10 - result.total_wickets)
                        match_result = f"{match.team_b} won by {wkts_left} wickets"
                    elif result.total_runs < target_inn1:
                        runs_margin = target_inn1 - result.total_runs
                        match_result = f"{match.team_a} won by {runs_margin} runs"
                    else:
                        match_result = "Match tied"

            match.last_seq = next_seq
            match.current_cycle = result.next_state.match_cycle
            match.current_innings = result.next_state.innings

            over_scored = False
            over_runs = 0
            actual_bucket = ""
            if result.over_completed or result.innings_completed:
                _, over_runs, actual_bucket = await score_completed_over(
                    db,
                    match_id,
                    state.match_cycle,
                    state.innings,
                    result.over_number,
                )
                over_scored = True

            await _prune_old_demo_cycles(db, match_id, match.current_cycle)
            await db.commit()
            await db.refresh(ball)
            _innings_cache.clear()
            _innings_cache[(match_id, state.match_cycle, state.innings)] = (
                next_seq,
                innings_balls + [ball],
            )

            payload = ball_to_dict(ball)
            if match_result:
                payload["match_result"] = match_result

            # Build updated full scorecard for live crease broadcast
            full_sc = await build_full_scorecard(
                db,
                match,
                innings_override=state.innings,
                cycle_override=state.match_cycle,
            )
            if match_result:
                full_sc["match_result"] = match_result
            scorecard_payload = {
                "type": "scorecard",
                "match_id": match_id,
                "seq": next_seq,
                "scorecard": full_sc,
            }

            if over_scored:
                leaderboard = await get_leaderboard(db, match_id)
                leaderboard_payload = {
                    "type": "leaderboard",
                    "match_id": match_id,
                    "match_cycle": state.match_cycle,
                    "innings": state.innings,
                    "over": result.over_number,
                    "over_runs": over_runs,
                    "actual_bucket": actual_bucket,
                    "leaderboard": leaderboard,
                }

            if result.innings_completed:
                completed_innings_info = (state.match_cycle, state.innings)

        ws_hub.append_ball(match_id, payload)
        ws_hub.broadcast(match_id, payload)
        if scorecard_payload is not None:
            ws_hub.broadcast(match_id, scorecard_payload)
        if leaderboard_payload is not None:
            ws_hub.broadcast(match_id, leaderboard_payload)

        _track_task(
            generate_and_broadcast_commentary(
                payload,
                force_llm=force_commentary_llm,
                session_factory=factory,
                over_completed=result.over_completed,
                innings_completed=result.innings_completed,
            )
        )
        if completed_innings_info is not None:
            cycle_done, innings_done = completed_innings_info
            _track_task(
                generate_and_broadcast_innings_summary(
                    match_id,
                    cycle_done,
                    innings_done,
                    session_factory=factory,
                )
            )
        return payload


async def warm_ring_buffer(match_id: str, session_factory=None) -> None:
    factory = session_factory or db_mod.async_session_factory
    async with factory() as db:
        res = await db.execute(
            select(Ball)
            .where(Ball.match_id == match_id)
            .order_by(Ball.seq.desc())
            .limit(200)
        )
        balls = list(reversed(res.scalars().all()))
        ws_hub.seed_ring_buffer(match_id, [ball_to_dict(b) for b in balls])


async def run_demo_simulator(stop_event: asyncio.Event | None = None) -> None:
    settings = get_settings()
    interval = settings.DEMO_BALL_INTERVAL_SECONDS
    while True:
        if stop_event and stop_event.is_set():
            break
        try:
            await publish_ball("demo")
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            logger.warning("Demo simulator tick failed: %s", exc)
        await asyncio.sleep(interval)
