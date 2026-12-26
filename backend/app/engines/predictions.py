from typing import Literal
from sqlalchemy import case, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Ball, Prediction, User

BucketType = Literal["0-5", "6-10", "11+"]
VALID_BUCKETS: tuple[BucketType, ...] = ("0-5", "6-10", "11+")
_BUCKET_INDEX: dict[str, int] = {b: i for i, b in enumerate(VALID_BUCKETS)}


def bucket_for_runs(runs: int) -> BucketType:
    if runs <= 5:
        return "0-5"
    if runs <= 10:
        return "6-10"
    return "11+"


def score_prediction(predicted_bucket: str, actual_bucket: str) -> int:
    if predicted_bucket not in _BUCKET_INDEX:
        raise ValueError(f"Invalid predicted bucket: {predicted_bucket}")
    if actual_bucket not in _BUCKET_INDEX:
        raise ValueError(f"Invalid actual bucket: {actual_bucket}")

    diff = abs(_BUCKET_INDEX[predicted_bucket] - _BUCKET_INDEX[actual_bucket])
    if diff == 0:
        return 10
    if diff == 1:
        return 3
    return 0


async def score_completed_over(
    db: AsyncSession,
    match_id: str,
    match_cycle: int,
    innings: int,
    over_number: int,
) -> tuple[int, int, str]:
    """
    Score all unscored predictions for a completed over.
    Returns (scored_count, over_runs, actual_bucket).
    """
    runs_res = await db.execute(
        select(func.coalesce(func.sum(Ball.runs_off_bat + Ball.extras), 0)).where(
            Ball.match_id == match_id,
            Ball.match_cycle == match_cycle,
            Ball.innings == innings,
            Ball.over_number == over_number,
        )
    )
    over_runs = int(runs_res.scalar_one() or 0)
    actual_bucket = bucket_for_runs(over_runs)

    preds_res = await db.execute(
        select(Prediction).where(
            Prediction.match_id == match_id,
            Prediction.match_cycle == match_cycle,
            Prediction.innings == innings,
            Prediction.over_number == over_number,
            Prediction.points.is_(None),
        )
    )
    preds = preds_res.scalars().all()
    for pred in preds:
        pred.points = score_prediction(pred.bucket, actual_bucket)

    return len(preds), over_runs, actual_bucket


async def get_leaderboard(db: AsyncSession, match_id: str) -> list[dict]:
    points_sum = func.coalesce(func.sum(Prediction.points), 0).label("points")
    correct_cnt = func.coalesce(
        func.sum(case((Prediction.points == 10, 1), else_=0)), 0
    ).label("correct_predictions")
    total_cnt = func.count(Prediction.id).label("total_predictions")

    stmt = (
        select(
            User.id,
            User.name,
            points_sum,
            correct_cnt,
            total_cnt,
        )
        .join(Prediction, Prediction.user_id == User.id)
        .where(Prediction.match_id == match_id)
        .group_by(User.id, User.name)
        .order_by(points_sum.desc(), correct_cnt.desc(), User.name.asc())
    )
    rows = (await db.execute(stmt)).all()
    return [
        {
            "rank": idx,
            "user_id": str(row.id),
            "name": row.name,
            "points": int(row.points),
            "correct_predictions": int(row.correct_predictions),
            "total_predictions": int(row.total_predictions),
        }
        for idx, row in enumerate(rows, start=1)
    ]
