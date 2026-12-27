import logging
from fastapi import APIRouter, Query, WebSocket, WebSocketDisconnect
from sqlalchemy import select

from app import db as db_mod
from app.engines.simulator import ball_to_dict
from app.engines.ws_hub import ws_hub
from app.models import Ball, Match

router = APIRouter(tags=["ws"])
logger = logging.getLogger("krikbuzz.ws")

WS_DEFAULT_REPLAY_WINDOW = 100


async def _fetch_missed_balls_from_db(match_id: str, since: int) -> list[dict]:
    missed: list[dict] = []
    async with db_mod.async_session_factory() as db:
        while True:
            res = await db.execute(
                select(Ball)
                .where(Ball.match_id == match_id, Ball.seq > since)
                .order_by(Ball.seq.asc())
                .limit(500)
            )
            page = [ball_to_dict(b) for b in res.scalars().all()]
            missed.extend(page)
            if len(page) < 500:
                return missed
            since = page[-1]["seq"]


async def _resolve_effective_since(match_id: str, since: int | None) -> int:
    if since is not None and since > 0:
        return since
    async with db_mod.async_session_factory() as db:
        res = await db.execute(select(Match.last_seq).where(Match.id == match_id))
        last_seq = int(res.scalar_one_or_none() or 0)
    return max(0, last_seq - WS_DEFAULT_REPLAY_WINDOW)


@router.websocket("/ws")
async def websocket_endpoint(
    websocket: WebSocket,
    matchId: str = Query(default="demo"),
    since: int | None = Query(default=None),
) -> None:
    client = None
    try:
        effective_since = await _resolve_effective_since(matchId, since)
        client = await ws_hub.connect_and_replay(
            websocket=websocket,
            match_id=matchId,
            since=effective_since,
            fetch_from_db=_fetch_missed_balls_from_db,
        )
        while True:
            await websocket.receive_text()
    except WebSocketDisconnect:
        pass
    except Exception as exc:
        logger.exception("WebSocket error: %s", exc)
    finally:
        if client is not None:
            ws_hub.disconnect(client)
