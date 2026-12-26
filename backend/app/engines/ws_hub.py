import asyncio
from collections import defaultdict, deque
from dataclasses import dataclass, field
from typing import Any, Awaitable, Callable
from fastapi import WebSocket


@dataclass(eq=False)
class WSClient:
    websocket: WebSocket
    match_id: str
    queue: asyncio.Queue[dict[str, Any]] = field(
        default_factory=lambda: asyncio.Queue(maxsize=50)
    )
    buffering: bool = True
    pending: deque[dict[str, Any]] = field(default_factory=deque)
    sender_task: asyncio.Task | None = None
    closed: bool = False


class WSHub:
    def __init__(self, ring_buffer_size: int = 200) -> None:
        self._ring_buffer_size = ring_buffer_size
        self._ring_buffers: dict[str, deque[dict[str, Any]]] = defaultdict(
            lambda: deque(maxlen=self._ring_buffer_size)
        )
        self._clients: dict[str, set[WSClient]] = defaultdict(set)

    def append_ball(self, match_id: str, ball_payload: dict[str, Any]) -> None:
        self._ring_buffers[match_id].append(ball_payload)

    def seed_ring_buffer(self, match_id: str, balls: list[dict[str, Any]]) -> None:
        buf = self._ring_buffers[match_id]
        buf.clear()
        for ball in balls[-self._ring_buffer_size :]:
            buf.append(ball)

    def get_missed_from_ring(
        self, match_id: str, since: int
    ) -> tuple[bool, list[dict[str, Any]]]:
        """
        Return (covered, balls) from the in-memory ring buffer.
        If `covered` is False, caller must fall back to DB.
        """
        buf = self._ring_buffers.get(match_id)
        if not buf:
            return (False, [])
        first_seq = buf[0]["seq"]
        if first_seq <= since + 1:
            return (True, [b for b in buf if b["seq"] > since])
        return (False, [])

    def active_listener_count(self, match_id: str) -> int:
        return len(self._clients.get(match_id, ()))

    def active_client_count(self, match_id: str) -> int:
        return self.active_listener_count(match_id)

    def update_ball_commentary(self, match_id: str, seq: int, commentary: str) -> None:
        buf = self._ring_buffers.get(match_id)
        if not buf:
            return
        for item in reversed(buf):
            if item.get("seq") == seq:
                item["commentary"] = commentary
                return

    def broadcast(self, match_id: str, message: dict[str, Any]) -> None:
        clients = list(self._clients.get(match_id, ()))
        for client in clients:
            if client.closed:
                continue
            if client.buffering:
                client.pending.append(message)
            else:
                try:
                    client.queue.put_nowait(message)
                except asyncio.QueueFull:
                    # Slow client: disconnect cleanly so other clients never lag
                    self._schedule_disconnect(client)

    def _schedule_disconnect(self, client: WSClient) -> None:
        if client.closed:
            return
        client.closed = True
        self._clients[client.match_id].discard(client)
        if client.sender_task and not client.sender_task.done():
            client.sender_task.cancel()
        asyncio.create_task(self._safe_close(client.websocket))

    @staticmethod
    async def _safe_close(websocket: WebSocket) -> None:
        try:
            await websocket.close(code=1008, reason="Slow consumer")
        except Exception:
            pass

    async def _sender_loop(self, client: WSClient) -> None:
        try:
            while not client.closed:
                msg = await client.queue.get()
                if client.closed:
                    break
                await client.websocket.send_json(msg)
        except asyncio.CancelledError:
            pass
        except Exception:
            pass
        finally:
            self.disconnect(client)

    async def connect_and_replay(
        self,
        websocket: WebSocket,
        match_id: str,
        since: int,
        fetch_from_db: Callable[[str, int], Awaitable[list[dict[str, Any]]]],
    ) -> WSClient:
        await websocket.accept()
        client = WSClient(websocket=websocket, match_id=match_id, buffering=True)
        self._clients[match_id].add(client)

        last_sent_seq = since
        try:
            covered, missed = self.get_missed_from_ring(match_id, since)
            if not covered:
                missed = await fetch_from_db(match_id, since)

            for ball_msg in missed:
                seq = ball_msg["seq"]
                if seq > last_sent_seq:
                    await websocket.send_json(ball_msg)
                    last_sent_seq = seq

            # Drain any live messages that arrived during DB/ring replay
            while client.pending:
                msg = client.pending.popleft()
                if msg.get("type") == "ball":
                    seq = msg["seq"]
                    if seq > last_sent_seq:
                        await websocket.send_json(msg)
                        last_sent_seq = seq
                else:
                    await websocket.send_json(msg)

            # No await between empty-check and setting buffering = False
            client.buffering = False
            client.sender_task = asyncio.create_task(self._sender_loop(client))
            return client
        except Exception:
            self.disconnect(client)
            raise

    def disconnect(self, client: WSClient) -> None:
        if client.closed:
            return
        client.closed = True
        self._clients[client.match_id].discard(client)
        if client.sender_task and not client.sender_task.done():
            client.sender_task.cancel()


ws_hub = WSHub(ring_buffer_size=200)
