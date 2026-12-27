from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.db import get_db
from app.engines.ai_service import answer_match_question
from app.schemas import AskRequest, AskResponse

router = APIRouter(prefix="/api/matches", tags=["ask"])


@router.post("/{match_id}/ask", response_model=AskResponse)
async def ask_match(
    match_id: str,
    body: AskRequest,
    db: AsyncSession = Depends(get_db),
) -> AskResponse:
    try:
        result = await answer_match_question(
            db, match_id, body.question, language=body.language
        )
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)
        ) from exc

    return AskResponse(answer=result["answer"])
