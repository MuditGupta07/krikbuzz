from fastapi import APIRouter, Query, WebSocket, WebSocketDisconnect
from sqlalchemy import select

from app.db import async_session_factory
from app.engines.simulator import ball_to_dict
from app.engines.ws_hub import ws_hub
from app.models import Ball

router = APIRouter(tags=["ws"])


async def _fetch_missed_balls_from_db(match_id: str, since: int) -> list[dict]:
    async with async_session_factory() as db:
        res = await db.execute(
            select(Ball)
            .where(Ball.match_id == match_id, Ball.seq > since)
            .order_by(Ball.seq.asc())
        )
        return [ball_to_dict(b) for b in res.scalars().all()]


@router.websocket("/ws")
async def websocket_endpoint(
    websocket: WebSocket,
    matchId: str = Query(default="demo"),
    since: int = Query(default=0, ge=0),
) -> None:
    client = None
    try:
        client = await ws_hub.connect_and_replay(
            websocket=websocket,
            match_id=matchId,
            since=since,
            fetch_from_db=_fetch_missed_balls_from_db,
        )
        while True:
            await websocket.receive_text()
    except WebSocketDisconnect:
        pass
    except Exception as exc:
        import logging
        logging.getLogger("krikbuzz.ws").exception("WebSocket error: %s", exc)
    finally:
        if client is not None:
            ws_hub.disconnect(client)
