from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth import require_role
from app.db import get_db
from app.engines.scorecard import DeliveryInput
from app.engines.simulator import ball_to_dict, build_full_scorecard, publish_ball
from app.models import Ball, Match, User
from app.schemas import (
    BallOut,
    BallsResponse,
    MatchOut,
    ScorecardOut,
    SimulateBallRequest,
)

router = APIRouter(prefix="/api/matches", tags=["matches"])


async def _build_match_out(db: AsyncSession, m: Match) -> MatchOut:
    sc = await build_full_scorecard(db, m)
    return MatchOut(
        id=m.id,
        title=m.title,
        team_a=m.team_a,
        team_b=m.team_b,
        status=m.status,
        current_cycle=m.current_cycle,
        current_innings=m.current_innings,
        last_seq=m.last_seq,
        nextOver=sc["nextOver"],
        scorecard=ScorecardOut(**sc),
    )


@router.get("", response_model=list[MatchOut])
async def list_matches(db: AsyncSession = Depends(get_db)) -> list[MatchOut]:
    res = await db.execute(select(Match).order_by(Match.id.asc()))
    matches = res.scalars().all()
    return [await _build_match_out(db, m) for m in matches]


@router.get("/{match_id}", response_model=MatchOut)
async def get_match(
    match_id: str,
    db: AsyncSession = Depends(get_db),
) -> MatchOut:
    res = await db.execute(select(Match).where(Match.id == match_id))
    match = res.scalar_one_or_none()
    if match is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Match not found"
        )
    return await _build_match_out(db, match)


@router.get("/{match_id}/scorecard", response_model=ScorecardOut)
async def get_match_scorecard(
    match_id: str,
    db: AsyncSession = Depends(get_db),
) -> ScorecardOut:
    res = await db.execute(select(Match).where(Match.id == match_id))
    match = res.scalar_one_or_none()
    if match is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Match not found"
        )
    sc = await build_full_scorecard(db, match)
    return ScorecardOut(**sc)


@router.get("/{match_id}/balls", response_model=BallsResponse)
async def get_balls(
    match_id: str,
    since: int = Query(default=0, ge=0),
    limit: int | None = Query(default=None, ge=1, le=500),
    db: AsyncSession = Depends(get_db),
) -> BallsResponse:
    match_res = await db.execute(select(Match.id).where(Match.id == match_id))
    if match_res.scalar_one_or_none() is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Match not found"
        )

    if since <= 0:
        # Fresh load: cap to the latest `limit` balls to avoid history flood
        res = await db.execute(
            select(Ball)
            .where(Ball.match_id == match_id)
            .order_by(Ball.seq.desc())
            .limit(limit or 150)
        )
        balls = list(reversed(res.scalars().all()))
    else:
        # Cursor replay: exact ordered balls strictly after `since`
        res = await db.execute(
            select(Ball)
            .where(Ball.match_id == match_id, Ball.seq > since)
            .order_by(Ball.seq.asc())
            .limit(limit)
        )
        balls = list(res.scalars().all())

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
