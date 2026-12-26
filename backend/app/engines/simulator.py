import asyncio
import random
from collections import defaultdict
from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import get_settings
from app.db import async_session_factory
from app.engines.scorecard import (
    DeliveryInput,
    InningsState,
    apply_delivery,
    compute_next_over,
    compute_run_rate,
    format_overs,
)
from app.engines.ws_hub import ws_hub
from app.models import Ball, Match

_match_locks: dict[str, asyncio.Lock] = defaultdict(asyncio.Lock)

BATTERS_IND = ["R. Sharma", "Y. Jaiswal", "V. Kohli", "S. Yadav", "H. Pandya", "R. Jadeja"]
BOWLERS_AUS = ["M. Starc", "P. Cummins", "J. Hazlewood", "A. Zampa", "G. Maxwell"]
BATTERS_AUS = ["T. Head", "M. Marsh", "S. Smith", "G. Maxwell", "M. Stoinis", "T. David"]
BOWLERS_IND = ["J. Bumrah", "M. Siraj", "A. Singh", "K. Yadav", "A. Patel"]

MAX_DEMO_BALLS = 20_000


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


def _generate_random_delivery(innings: int, legal_balls: int) -> DeliveryInput:
    batters = BATTERS_IND if innings == 1 else BATTERS_AUS
    bowlers = BOWLERS_AUS if innings == 1 else BOWLERS_IND
    batter = batters[(legal_balls // 3) % len(batters)]
    bowler = bowlers[(legal_balls // 6) % len(bowlers)]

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


async def _prune_old_demo_cycles(db: AsyncSession, match_id: str, current_cycle: int) -> None:
    if match_id != "demo" or current_cycle <= 2:
        return
    count_res = await db.execute(
        select(func.count(Ball.id)).where(Ball.match_id == match_id)
    )
    total = count_res.scalar_one() or 0
    if total <= MAX_DEMO_BALLS:
        return

    # Delete only whole completed older cycles, keeping at least the current & previous cycle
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
    session_factory=async_session_factory,
) -> dict:
    """
    Single locked ball publisher for both simulator and admin /simulate.
    Guarantees strictly monotonic seq per match with zero collisions.
    """
    lock = get_match_lock(match_id)
    async with lock:
        async with session_factory() as db:
            match_res = await db.execute(select(Match).where(Match.id == match_id))
            match = match_res.scalar_one_or_none()
            if match is None:
                raise ValueError(f"Match '{match_id}' not found")

            last_ball_res = await db.execute(
                select(Ball)
                .where(
                    Ball.match_id == match_id,
                    Ball.match_cycle == match.current_cycle,
                    Ball.innings == match.current_innings,
                )
                .order_by(Ball.seq.desc())
                .limit(1)
            )
            last_ball = last_ball_res.scalar_one_or_none()

            if last_ball is not None:
                state = InningsState(
                    match_cycle=match.current_cycle,
                    innings=match.current_innings,
                    runs=last_ball.total_runs,
                    wickets=last_ball.total_wickets,
                    legal_balls=last_ball.legal_balls,
                )
            else:
                state = InningsState(
                    match_cycle=match.current_cycle,
                    innings=match.current_innings,
                    runs=0,
                    wickets=0,
                    legal_balls=0,
                )

            delivery = ball_input or _generate_random_delivery(
                state.innings, state.legal_balls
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

            match.last_seq = next_seq
            match.current_cycle = result.next_state.match_cycle
            match.current_innings = result.next_state.innings

            await _prune_old_demo_cycles(db, match_id, match.current_cycle)
            await db.commit()
            await db.refresh(ball)

            payload = ball_to_dict(ball)

        ws_hub.append_ball(match_id, payload)
        ws_hub.broadcast(match_id, payload)
        return payload


async def warm_ring_buffer(match_id: str, session_factory=async_session_factory) -> None:
    async with session_factory() as db:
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
        except Exception:
            # Keep background loop resilient across transient DB hiccups
            pass
        await asyncio.sleep(interval)
