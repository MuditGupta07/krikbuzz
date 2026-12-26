from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth import require_role
from app.db import get_db
from app.engines.scorecard import (
    DeliveryInput,
    compute_next_over,
    compute_run_rate,
    format_overs,
)
from app.engines.simulator import ball_to_dict, publish_ball
from app.models import Ball, Match, User
from app.schemas import (
    BallOut,
    BallsResponse,
    MatchOut,
    ScorecardOut,
    SimulateBallRequest,
)

router = APIRouter(prefix="/api/matches", tags=["matches"])


@router.get("", response_model=list[MatchOut])
async def list_matches(db: AsyncSession = Depends(get_db)) -> list[MatchOut]:
    res = await db.execute(select(Match).order_by(Match.id.asc()))
    matches = res.scalars().all()
    out: list[MatchOut] = []

    for m in matches:
        last_ball_res = await db.execute(
            select(Ball)
            .where(
                Ball.match_id == m.id,
                Ball.match_cycle == m.current_cycle,
                Ball.innings == m.current_innings,
            )
            .order_by(Ball.seq.desc())
            .limit(1)
        )
        last_ball = last_ball_res.scalar_one_or_none()
        runs = last_ball.total_runs if last_ball else 0
        wickets = last_ball.total_wickets if last_ball else 0
        legal_balls = last_ball.legal_balls if last_ball else 0
        next_over = compute_next_over(legal_balls)

        out.append(
            MatchOut(
                id=m.id,
                title=m.title,
                team_a=m.team_a,
                team_b=m.team_b,
                status=m.status,
                current_cycle=m.current_cycle,
                current_innings=m.current_innings,
                last_seq=m.last_seq,
                nextOver=next_over,
                scorecard=ScorecardOut(
                    runs=runs,
                    wickets=wickets,
                    legal_balls=legal_balls,
                    overs=format_overs(legal_balls),
                    run_rate=compute_run_rate(runs, legal_balls),
                    nextOver=next_over,
                ),
            )
        )
    return out


@router.get("/{match_id}/balls", response_model=BallsResponse)
async def get_balls(
    match_id: str,
    since: int = Query(default=0, ge=0),
    db: AsyncSession = Depends(get_db),
) -> BallsResponse:
    match_res = await db.execute(select(Match.id).where(Match.id == match_id))
    if match_res.scalar_one_or_none() is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Match not found"
        )

    res = await db.execute(
        select(Ball)
        .where(Ball.match_id == match_id, Ball.seq > since)
        .order_by(Ball.seq.asc())
    )
    balls = res.scalars().all()
    return BallsResponse(balls=[BallOut(**ball_to_dict(b)) for b in balls])


@router.post("/{match_id}/simulate")
async def simulate_ball(
    match_id: str,
    body: SimulateBallRequest | None = None,
    _admin: User = Depends(require_role("admin")),
) -> dict:
    delivery = None
    if body is not None:
        delivery = DeliveryInput(
            batter=body.batter or "Batter",
            bowler=body.bowler or "Bowler",
            runs_off_bat=body.runs_off_bat,
            extras=body.extras,
            extra_type=body.extra_type,
            is_wicket=body.is_wicket,
            wicket_type=body.wicket_type,
        )
    try:
        return await publish_ball(match_id, delivery, force_commentary_llm=True)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)
        ) from exc
