from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth import get_current_user
from app.db import get_db
from app.engines.moderation import check_moderation
from app.engines.rate_limit import chat_rate_limiter
from app.engines.ws_hub import ws_hub
from app.models import ChatMessage, Match, User
from app.schemas import ChatCreateRequest, ChatMessageOut

router = APIRouter(prefix="/api/matches", tags=["chat"])


def _chat_to_dict(msg: ChatMessage) -> dict:
    return {
        "type": "chat",
        "id": msg.id,
        "match_id": msg.match_id,
        "user_id": str(msg.user_id),
        "user_name": msg.user_name,
        "text": msg.text,
        "created_at": msg.created_at.isoformat() if msg.created_at else "",
    }


@router.get("/{match_id}/chat", response_model=list[ChatMessageOut])
async def get_chat_messages(
    match_id: str,
    db: AsyncSession = Depends(get_db),
) -> list[ChatMessageOut]:
    match_res = await db.execute(select(Match.id).where(Match.id == match_id))
    if match_res.scalar_one_or_none() is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Match not found"
        )

    res = await db.execute(
        select(ChatMessage)
        .where(ChatMessage.match_id == match_id)
        .order_by(ChatMessage.created_at.desc(), ChatMessage.id.desc())
        .limit(50)
    )
    rows = list(reversed(res.scalars().all()))
    return [
        ChatMessageOut(
            id=r.id,
            match_id=r.match_id,
            user_id=str(r.user_id),
            user_name=r.user_name,
            text=r.text,
            created_at=r.created_at.isoformat() if r.created_at else "",
        )
        for r in rows
    ]


@router.post(
    "/{match_id}/chat",
    response_model=ChatMessageOut,
    status_code=status.HTTP_201_CREATED,
)
async def post_chat_message(
    match_id: str,
    body: ChatCreateRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> ChatMessageOut:
    match_res = await db.execute(select(Match.id).where(Match.id == match_id))
    if match_res.scalar_one_or_none() is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Match not found"
        )

    text = body.text.strip()
    if not text:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Message cannot be empty",
        )

    # Step 1: Per-user sliding-window rate limit (5 msgs / 10s -> 429)
    allowed_rate, retry_after = chat_rate_limiter.allow(str(user.id))
    if not allowed_rate:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Rate limit exceeded (max 5 messages per 10 seconds)",
            headers={"Retry-After": f"{max(1, int(retry_after) + 1)}"},
        )

    # Step 2 & 3: Local English+Hinglish filter, then async LLM moderation (2s, fail-open)
    is_allowed, reason = await check_moderation(text)
    if not is_allowed:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=reason or "Abusive content is not allowed",
        )

    # Step 4: Persist and broadcast via WebSocket
    msg = ChatMessage(
        match_id=match_id,
        user_id=user.id,
        user_name=user.name,
        text=text,
    )
    db.add(msg)
    await db.commit()
    await db.refresh(msg)

    payload = _chat_to_dict(msg)
    ws_hub.broadcast(match_id, payload)

    return ChatMessageOut(
        id=msg.id,
        match_id=msg.match_id,
        user_id=str(msg.user_id),
        user_name=msg.user_name,
        text=msg.text,
        created_at=msg.created_at.isoformat() if msg.created_at else "",
    )
