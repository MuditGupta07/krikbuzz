from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth import get_current_user
from app.db import get_db
from app.engines.predictions import get_leaderboard
from app.engines.scorecard import compute_next_over
from app.models import Ball, Match, Prediction, User
from app.schemas import LeaderboardEntryOut, PredictionCreateRequest, PredictionOut

router = APIRouter(prefix="/api/matches", tags=["predictions"])


@router.post(
    "/{match_id}/predictions",
    response_model=PredictionOut,
    status_code=status.HTTP_201_CREATED,
)
async def create_prediction(
    match_id: str,
    body: PredictionCreateRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> PredictionOut:
    match_res = await db.execute(select(Match).where(Match.id == match_id))
    match = match_res.scalar_one_or_none()
    if match is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Match not found"
        )

    if body.innings != match.current_innings:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Predictions are only accepted for the current innings",
        )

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
    legal_balls = last_ball.legal_balls if last_ball else 0
    next_over = compute_next_over(legal_balls)

    if body.over < next_over:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Over {body.over} has already started",
        )
    if body.over != next_over:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Predictions are only open for nextOver={next_over}",
        )

    # Also lock if an illegal ball (wide/noball) has already been bowled in this over
    started_res = await db.execute(
        select(Ball.id)
        .where(
            Ball.match_id == match_id,
            Ball.match_cycle == match.current_cycle,
            Ball.innings == match.current_innings,
            Ball.over_number == body.over,
        )
        .limit(1)
    )
    if started_res.scalar_one_or_none() is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Over {body.over} has already started",
        )

    prediction = Prediction(
        match_id=match_id,
        user_id=user.id,
        match_cycle=match.current_cycle,
        innings=body.innings,
        over_number=body.over,
        bucket=body.bucket,
        points=None,
    )
    db.add(prediction)
    try:
        await db.commit()
    except IntegrityError as exc:
        await db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="You have already submitted a prediction for this over",
        ) from exc

    await db.refresh(prediction)
    return PredictionOut(
        id=prediction.id,
        match_id=prediction.match_id,
        user_id=str(prediction.user_id),
        match_cycle=prediction.match_cycle,
        innings=prediction.innings,
        over=prediction.over_number,
        bucket=prediction.bucket,
        points=prediction.points,
        created_at=prediction.created_at.isoformat() if prediction.created_at else "",
    )


@router.get("/{match_id}/leaderboard", response_model=list[LeaderboardEntryOut])
async def match_leaderboard(
    match_id: str,
    db: AsyncSession = Depends(get_db),
) -> list[LeaderboardEntryOut]:
    match_res = await db.execute(select(Match.id).where(Match.id == match_id))
    if match_res.scalar_one_or_none() is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Match not found"
        )

    entries = await get_leaderboard(db, match_id)
    return [LeaderboardEntryOut(**entry) for entry in entries]
