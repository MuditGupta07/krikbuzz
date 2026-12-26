import asyncio
import json
import os
import socket
import tempfile
import time
from pathlib import Path

import httpx
import pytest
import pytest_asyncio
import uvicorn
import websockets

from app.config import get_settings


def _get_free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


@pytest_asyncio.fixture
async def live_server():
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmpdir:
        db_path = Path(tmpdir) / "test_slice1.db"
        os.environ["DATABASE_URL"] = f"sqlite+aiosqlite:///{db_path.as_posix()}"
        os.environ["DEMO_BALL_INTERVAL_SECONDS"] = "60.0"
        get_settings.cache_clear()

        # Rebuild engine & session factory for this isolated test DB
        import app.db as db_mod
        import app.engines.simulator as sim_mod
        import app.routers.ws as ws_mod
        import app.main as main_mod
        from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

        test_engine = db_mod.build_engine(os.environ["DATABASE_URL"])
        test_session_factory = async_sessionmaker(
            bind=test_engine, class_=AsyncSession, expire_on_commit=False
        )

        db_mod.engine = test_engine
        db_mod.async_session_factory = test_session_factory
        sim_mod.async_session_factory = test_session_factory
        ws_mod.async_session_factory = test_session_factory
        main_mod.async_session_factory = test_session_factory
        sim_mod._match_locks.clear()
        ws_mod.ws_hub._ring_buffers.clear()
        ws_mod.ws_hub._clients.clear()

        port = _get_free_port()
        config = uvicorn.Config(
            main_mod.app,
            host="127.0.0.1",
            port=port,
            log_level="warning",
        )
        server = uvicorn.Server(config)
        task = asyncio.create_task(server.serve())

        base_url = f"http://127.0.0.1:{port}"
        ws_url = f"ws://127.0.0.1:{port}"

        # Wait until server is ready
        async with httpx.AsyncClient(base_url=base_url) as client:
            for _ in range(50):
                try:
                    r = await client.get("/api/health")
                    if r.status_code == 200:
                        break
                except Exception:
                    pass
                await asyncio.sleep(0.05)

        try:
            yield base_url, ws_url
        finally:
            server.should_exit = True
            await task
            await test_engine.dispose()


@pytest.mark.asyncio
async def test_slice1_rest_auth_and_simulate(live_server):
    base_url, _ = live_server
    settings = get_settings()

    async with httpx.AsyncClient(base_url=base_url) as client:
        # 1. Health
        r_health = await client.get("/api/health")
        assert r_health.status_code == 200
        assert r_health.json() == {"status": "ok"}

        # 2. Signup
        r_signup = await client.post(
            "/api/auth/signup",
            json={
                "email": "newfan@example.com",
                "password": "Password123!",
                "name": "New Fan",
            },
        )
        assert r_signup.status_code in (200, 201)
        signup_data = r_signup.json()
        assert "token" in signup_data
        assert signup_data["user"]["role"] == "fan"
        fan_token = signup_data["token"]

        # Duplicate signup rejected
        r_dup = await client.post(
            "/api/auth/signup",
            json={
                "email": "newfan@example.com",
                "password": "Password123!",
                "name": "New Fan",
            },
        )
        assert r_dup.status_code == 409

        # 3. Admin login
        r_admin_login = await client.post(
            "/api/auth/login",
            json={
                "email": settings.ADMIN_EMAIL,
                "password": settings.ADMIN_PASSWORD,
            },
        )
        assert r_admin_login.status_code == 200
        admin_data = r_admin_login.json()
        assert admin_data["user"]["role"] == "admin"
        admin_token = admin_data["token"]

        # Wrong password -> 401
        r_bad_login = await client.post(
            "/api/auth/login",
            json={"email": settings.ADMIN_EMAIL, "password": "wrong"},
        )
        assert r_bad_login.status_code == 401

        # 4. Simulate authz: unauth -> 401, fan -> 403, admin -> 200
        r_unauth = await client.post("/api/matches/demo/simulate")
        assert r_unauth.status_code == 401

        r_fan_sim = await client.post(
            "/api/matches/demo/simulate",
            headers={"Authorization": f"Bearer {fan_token}"},
        )
        assert r_fan_sim.status_code == 403

        # Admin simulates 3 balls
        seqs = []
        for runs in (4, 1, 6):
            r_sim = await client.post(
                "/api/matches/demo/simulate",
                headers={"Authorization": f"Bearer {admin_token}"},
                json={"runs_off_bat": runs},
            )
            assert r_sim.status_code == 200
            seqs.append(r_sim.json()["seq"])

        assert seqs == sorted(seqs)
        assert len(set(seqs)) == 3

        # 5. GET /api/matches
        r_matches = await client.get("/api/matches")
        assert r_matches.status_code == 200
        matches = r_matches.json()
        demo = next(m for m in matches if m["id"] == "demo")
        assert "nextOver" in demo
        assert demo["last_seq"] >= seqs[-1]

        # 6. GET /api/matches/demo/balls?since=
        since_val = seqs[0]
        r_balls = await client.get(f"/api/matches/demo/balls?since={since_val}")
        assert r_balls.status_code == 200
        balls = r_balls.json()["balls"]
        ball_seqs = [b["seq"] for b in balls]
        assert all(s > since_val for s in ball_seqs)
        assert ball_seqs == sorted(ball_seqs)
        assert seqs[1] in ball_seqs and seqs[2] in ball_seqs


@pytest.mark.asyncio
async def test_slice1_ws_replay_and_50_client_fanout(live_server):
    base_url, ws_url = live_server
    settings = get_settings()

    async with httpx.AsyncClient(base_url=base_url) as client:
        r_login = await client.post(
            "/api/auth/login",
            json={
                "email": settings.ADMIN_EMAIL,
                "password": settings.ADMIN_PASSWORD,
            },
        )
        admin_token = r_login.json()["token"]

        # Seed 5 balls before connecting
        initial_seqs = []
        for _ in range(5):
            r = await client.post(
                "/api/matches/demo/simulate",
                headers={"Authorization": f"Bearer {admin_token}"},
                json={"runs_off_bat": 2},
            )
            assert r.status_code == 200
            initial_seqs.append(r.json()["seq"])

        # Reconnect replay test: ask for since=initial_seqs[1], expect initial_seqs[2..4] then live ball
        replay_since = initial_seqs[1]
        expected_missed = initial_seqs[2:]

        async with websockets.connect(
            f"{ws_url}/ws?matchId=demo&since={replay_since}"
        ) as ws:
            received_missed = []
            for _ in expected_missed:
                msg = json.loads(await asyncio.wait_for(ws.recv(), timeout=2.0))
                assert msg["type"] == "ball"
                received_missed.append(msg["seq"])
            assert received_missed == expected_missed

            # Now trigger a live ball and ensure it arrives in order with no duplicates
            r_live = await client.post(
                "/api/matches/demo/simulate",
                headers={"Authorization": f"Bearer {admin_token}"},
                json={"runs_off_bat": 6},
            )
            live_seq = r_live.json()["seq"]
            live_msg = json.loads(await asyncio.wait_for(ws.recv(), timeout=2.0))
            assert live_msg["type"] == "ball"
            assert live_msg["seq"] == live_seq
            assert live_seq > received_missed[-1]

        # 50-concurrent-client WebSocket fan-out test (<1s delivery)
        current_since = live_seq
        conns = await asyncio.gather(
            *[
                websockets.connect(f"{ws_url}/ws?matchId=demo&since={current_since}")
                for _ in range(50)
            ]
        )
        try:
            t0 = time.perf_counter()
            r_fanout = await client.post(
                "/api/matches/demo/simulate",
                headers={"Authorization": f"Bearer {admin_token}"},
                json={"runs_off_bat": 4},
            )
            assert r_fanout.status_code == 200
            target_seq = r_fanout.json()["seq"]

            async def _recv_target(ws_conn):
                while True:
                    data = json.loads(await asyncio.wait_for(ws_conn.recv(), timeout=2.0))
                    if data.get("type") == "ball" and data.get("seq") == target_seq:
                        return data["seq"]

            results = await asyncio.gather(*[_recv_target(c) for c in conns])
            elapsed = time.perf_counter() - t0
            assert all(seq == target_seq for seq in results)
            assert elapsed < 1.0, f"50-client fanout took {elapsed:.3f}s (>= 1.0s)"
        finally:
            await asyncio.gather(*[c.close() for c in conns], return_exceptions=True)
