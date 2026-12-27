import asyncio
import json
import os
import socket
import tempfile
from pathlib import Path
from unittest.mock import AsyncMock, patch

import httpx
import pytest
import pytest_asyncio
import uvicorn
import websockets

from app.config import get_settings
from app.engines.ai_service import verify_numbers_grounded
from app.engines.rate_limit import chat_rate_limiter


def _get_free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


@pytest_asyncio.fixture
async def slice2_server():
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmpdir:
        db_path = Path(tmpdir) / "test_slice2.db"
        os.environ["DATABASE_URL"] = f"sqlite+aiosqlite:///{db_path.as_posix()}"
        os.environ["DEMO_BALL_INTERVAL_SECONDS"] = "60.0"
        os.environ["GROQ_API_KEY"] = ""
        os.environ["GEMINI_API_KEY"] = ""
        get_settings.cache_clear()
        chat_rate_limiter.reset()

        import app.db as db_mod
        import app.engines.ai_service as ai_mod
        import app.engines.simulator as sim_mod
        import app.main as main_mod
        import app.routers.ws as ws_mod
        from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

        test_engine = db_mod.build_engine(os.environ["DATABASE_URL"])
        test_session_factory = async_sessionmaker(
            bind=test_engine, class_=AsyncSession, expire_on_commit=False
        )

        db_mod.engine = test_engine
        db_mod.async_session_factory = test_session_factory
        ws_mod.async_session_factory = test_session_factory
        main_mod.async_session_factory = test_session_factory
        sim_mod._match_locks.clear()
        ws_mod.ws_hub._ring_buffers.clear()
        ws_mod.ws_hub._clients.clear()

        # Prevent the background demo loop from injecting random ball #1 on startup
        # so prediction-locking and Ask-the-Match stat assertions are deterministic.
        async def _noop_simulator(stop_event=None):
            if stop_event is not None:
                await stop_event.wait()

        original_sim = main_mod.run_demo_simulator
        main_mod.run_demo_simulator = _noop_simulator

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
            main_mod.run_demo_simulator = original_sim
            await test_engine.dispose()


async def _signup(client: httpx.AsyncClient, email: str, name: str) -> str:
    r = await client.post(
        "/api/auth/signup",
        json={"email": email, "password": "Password123!", "name": name},
    )
    assert r.status_code in (200, 201)
    return r.json()["token"]


async def _admin_login(client: httpx.AsyncClient) -> str:
    settings = get_settings()
    r = await client.post(
        "/api/auth/login",
        json={"email": settings.ADMIN_EMAIL, "password": settings.ADMIN_PASSWORD},
    )
    assert r.status_code == 200
    return r.json()["token"]


@pytest.mark.asyncio
async def test_predictions_locking_duplicate_autoscore_and_leaderboard(slice2_server):
    base_url, ws_url = slice2_server

    async with httpx.AsyncClient(base_url=base_url) as client:
        admin_token = await _admin_login(client)
        fan1 = await _signup(client, "fan1@example.com", "Alice")
        fan2 = await _signup(client, "fan2@example.com", "Bob")
        fan3 = await _signup(client, "fan3@example.com", "Charlie")

        # Unauthenticated prediction rejected
        r_unauth = await client.post(
            "/api/matches/demo/predictions",
            json={"innings": 1, "over": 0, "bucket": "6-10"},
        )
        assert r_unauth.status_code == 401

        # Before over 0 starts: nextOver == 0
        r_p1 = await client.post(
            "/api/matches/demo/predictions",
            headers={"Authorization": f"Bearer {fan1}"},
            json={"innings": 1, "over": 0, "bucket": "6-10"},
        )
        assert r_p1.status_code == 201

        # Duplicate prediction by fan1 for same over -> 409
        r_dup = await client.post(
            "/api/matches/demo/predictions",
            headers={"Authorization": f"Bearer {fan1}"},
            json={"innings": 1, "over": 0, "bucket": "0-5"},
        )
        assert r_dup.status_code == 409

        # Invalid bucket -> 422
        r_bad_bucket = await client.post(
            "/api/matches/demo/predictions",
            headers={"Authorization": f"Bearer {fan2}"},
            json={"innings": 1, "over": 0, "bucket": "99+"},
        )
        assert r_bad_bucket.status_code == 422

        # fan2 predicts adjacent ("0-5"), fan3 predicts far ("11+")
        # Wait: let's make over 0 score exactly 8 runs (bucket "6-10") ->
        # Alice ("6-10") = 10 pts, Bob ("0-5") = 3 pts, Charlie ("11+") = 3 pts.
        # Better: make over 0 score 4 runs ("0-5") so Alice=3, Bob=10, Charlie=0!
        r_p2 = await client.post(
            "/api/matches/demo/predictions",
            headers={"Authorization": f"Bearer {fan2}"},
            json={"innings": 1, "over": 0, "bucket": "0-5"},
        )
        assert r_p2.status_code == 201
        r_p3 = await client.post(
            "/api/matches/demo/predictions",
            headers={"Authorization": f"Bearer {fan3}"},
            json={"innings": 1, "over": 0, "bucket": "11+"},
        )
        assert r_p3.status_code == 201

        async with websockets.connect(f"{ws_url}/ws?matchId=demo&since=0") as ws:
            # Bowl 1st ball of over 0 (1 run)
            r_b1 = await client.post(
                "/api/matches/demo/simulate",
                headers={"Authorization": f"Bearer {admin_token}"},
                json={"batter": "V. Kohli", "bowler": "M. Starc", "runs_off_bat": 1},
            )
            assert r_b1.status_code == 200

            # Over 0 has now started -> reject new prediction for over 0
            fan4 = await _signup(client, "fan4@example.com", "Dana")
            r_locked = await client.post(
                "/api/matches/demo/predictions",
                headers={"Authorization": f"Bearer {fan4}"},
                json={"innings": 1, "over": 0, "bucket": "0-5"},
            )
            assert r_locked.status_code in (400, 409)

            # Bowl remaining 5 balls of over 0 totaling 4 runs (1+0+1+1+1+0 = 4 -> bucket "0-5")
            for runs in (0, 1, 1, 1, 0):
                r_b = await client.post(
                    "/api/matches/demo/simulate",
                    headers={"Authorization": f"Bearer {admin_token}"},
                    json={"batter": "V. Kohli", "bowler": "M. Starc", "runs_off_bat": runs},
                )
                assert r_b.status_code == 200

            # Confirm WS received a leaderboard broadcast
            got_leaderboard = False
            got_commentary = False
            deadline = asyncio.get_event_loop().time() + 3.0
            while asyncio.get_event_loop().time() < deadline and not (
                got_leaderboard and got_commentary
            ):
                remaining = max(0.1, deadline - asyncio.get_event_loop().time())
                msg = json.loads(await asyncio.wait_for(ws.recv(), timeout=remaining))
                if msg.get("type") == "leaderboard":
                    got_leaderboard = True
                    assert msg["actual_bucket"] == "0-5"
                    assert msg["over_runs"] == 4
                elif msg.get("type") == "commentary":
                    got_commentary = True

            assert got_leaderboard is True
            assert got_commentary is True

        # Check REST leaderboard ranking: Bob (10) > Alice (3) > Charlie (0)
        r_lb = await client.get("/api/matches/demo/leaderboard")
        assert r_lb.status_code == 200
        lb = r_lb.json()
        assert [(e["name"], e["points"], e["correct_predictions"]) for e in lb] == [
            ("Bob", 10, 1),
            ("Alice", 3, 0),
            ("Charlie", 0, 0),
        ]


@pytest.mark.asyncio
async def test_chat_rate_limit_moderation_and_ws_broadcast(slice2_server):
    base_url, ws_url = slice2_server

    async with httpx.AsyncClient(base_url=base_url) as client:
        fan_token = await _signup(client, "chatter@example.com", "Chatter")

        async with websockets.connect(f"{ws_url}/ws?matchId=demo&since=0") as ws:
            # Abusive English & Hinglish messages -> 422 (don't count as saved chat)
            # First test clean message broadcast + rate limit window:
            for i in range(5):
                r = await client.post(
                    "/api/matches/demo/chat",
                    headers={"Authorization": f"Bearer {fan_token}"},
                    json={"text": f"Great shot {i}!"},
                )
                assert r.status_code == 201

            # 6th message within 10s -> 429
            r_6 = await client.post(
                "/api/matches/demo/chat",
                headers={"Authorization": f"Bearer {fan_token}"},
                json={"text": "One too many!"},
            )
            assert r_6.status_code == 429

            # Confirm WS received all 5 chat messages
            chat_texts = []
            while len(chat_texts) < 5:
                msg = json.loads(await asyncio.wait_for(ws.recv(), timeout=2.0))
                if msg.get("type") == "chat":
                    chat_texts.append(msg["text"])
            assert chat_texts == [f"Great shot {i}!" for i in range(5)]

        # GET last 50 chat messages
        r_hist = await client.get("/api/matches/demo/chat")
        assert r_hist.status_code == 200
        assert len(r_hist.json()) == 5

        # Separate user tests moderation (English + Hinglish) -> 422
        mod_token = await _signup(client, "modtest@example.com", "ModTest")
        for bad_text in ("You are an idiot!", "kya bakwas bc", "total f.u.c.k"):
            r_bad = await client.post(
                "/api/matches/demo/chat",
                headers={"Authorization": f"Bearer {mod_token}"},
                json={"text": bad_text},
            )
            assert r_bad.status_code == 422, f"Expected 422 for '{bad_text}', got {r_bad.status_code}"


@pytest.mark.asyncio
async def test_ask_accuracy_refusal_commentary_and_numeric_guardrail(slice2_server):
    base_url, _ = slice2_server

    async with httpx.AsyncClient(base_url=base_url) as client:
        admin_token = await _admin_login(client)

        # Simulate controlled deliveries: Kohli scores 10 (4+6), Rohit scores 1
        for payload in (
            {"batter": "V. Kohli", "bowler": "M. Starc", "runs_off_bat": 4},
            {"batter": "V. Kohli", "bowler": "M. Starc", "runs_off_bat": 6},
            {"batter": "R. Sharma", "bowler": "M. Starc", "runs_off_bat": 1},
            {"batter": "R. Sharma", "bowler": "M. Starc", "runs_off_bat": 0, "is_wicket": True, "wicket_type": "bowled"},
        ):
            r = await client.post(
                "/api/matches/demo/simulate",
                headers={"Authorization": f"Bearer {admin_token}"},
                json=payload,
            )
            assert r.status_code == 200

        # Wait briefly for async commentary to persist
        await asyncio.sleep(0.3)
        r_balls = await client.get("/api/matches/demo/balls?since=0")
        assert r_balls.status_code == 200
        balls = r_balls.json()["balls"]
        assert len(balls) == 4
        assert all(b["commentary"] for b in balls)

        # Top scorer accuracy
        r_top = await client.post(
            "/api/matches/demo/ask",
            json={"question": "Who is the top scorer?"},
        )
        assert r_top.status_code == 200
        top_ans = r_top.json()["answer"]
        assert "V. Kohli" in top_ans
        assert "10" in top_ans

        # Score accuracy
        r_score = await client.post(
            "/api/matches/demo/ask",
            json={"question": "What is the current score?"},
        )
        assert r_score.status_code == 200
        assert "11/1" in r_score.json()["answer"]

        # Out-of-scope refusal
        r_refuse = await client.post(
            "/api/matches/demo/ask",
            json={"question": "What is the weather forecast tomorrow?"},
        )
        assert r_refuse.status_code == 200
        refuse_ans = r_refuse.json()["answer"].lower()
        assert any(
            phrase in refuse_ans
            for phrase in (
                "don't have that information",
                "don't have data",
                "current match data",
                "cannot",
                "only answer",
                "only analyze",
            )
        )

        # Direct unit assertion for numeric guardrail
        source = {"runs": 11, "wickets": 1, "top_scorer": {"name": "V. Kohli", "runs": 10}}
        assert verify_numbers_grounded("V. Kohli has 10 runs with team at 11/1.", source) is True
        assert verify_numbers_grounded("V. Kohli smashed 99 runs today!", source) is False

        # Integration check: if LLM hallucinates a number, answer falls back to deterministic grounded stats
        os.environ["GEMINI_API_KEY"] = "fake-key-for-mock"
        get_settings.cache_clear()
        with patch(
            "app.engines.ai_service._call_gemini_text",
            new=AsyncMock(return_value="V. Kohli is top scorer with 999 runs!"),
        ):
            r_guard = await client.post(
                "/api/matches/demo/ask",
                json={"question": "Who is the top scorer?"},
            )
            assert r_guard.status_code == 200
            guarded_ans = r_guard.json()["answer"]
            assert "999" not in guarded_ans
            assert "V. Kohli" in guarded_ans and "10" in guarded_ans
        os.environ["GEMINI_API_KEY"] = ""
        get_settings.cache_clear()


@pytest.mark.asyncio
async def test_grounded_analyst_comparative_tactical_and_multilang(slice2_server):
    base_url, _ = slice2_server

    async with httpx.AsyncClient(base_url=base_url) as client:
        admin_token = await _admin_login(client)

        # Over 0 (6 legal balls = 14 runs, 2 fours + 1 six -> most expensive so far)
        over0 = [
            {"batter": "V. Kohli", "bowler": "M. Starc", "runs_off_bat": 4},
            {"batter": "V. Kohli", "bowler": "M. Starc", "runs_off_bat": 6},
            {"batter": "R. Sharma", "bowler": "M. Starc", "runs_off_bat": 4},
            {"batter": "R. Sharma", "bowler": "M. Starc", "runs_off_bat": 0},
            {"batter": "R. Sharma", "bowler": "M. Starc", "runs_off_bat": 0},
            {"batter": "R. Sharma", "bowler": "M. Starc", "runs_off_bat": 0},
        ]
        # Over 1 (2 balls = 2 runs)
        over1 = [
            {"batter": "V. Kohli", "bowler": "P. Cummins", "runs_off_bat": 1},
            {"batter": "R. Sharma", "bowler": "P. Cummins", "runs_off_bat": 1},
        ]
        for payload in over0 + over1:
            r = await client.post(
                "/api/matches/demo/simulate",
                headers={"Authorization": f"Bearer {admin_token}"},
                json=payload,
            )
            assert r.status_code == 200

        # Comparative strike-rate question
        r_cmp = await client.post(
            "/api/matches/demo/ask",
            json={"question": "Compare the top 2 batters' strike rates"},
        )
        assert r_cmp.status_code == 200
        cmp_ans = r_cmp.json()["answer"]
        assert "V. Kohli" in cmp_ans and "R. Sharma" in cmp_ans and "SR" in cmp_ans

        # Most expensive over (Over 1 in 1-indexed display = 14 runs)
        r_exp = await client.post(
            "/api/matches/demo/ask",
            json={"question": "Which over was the most expensive?"},
        )
        assert r_exp.status_code == 200
        exp_ans = r_exp.json()["answer"]
        assert "Over 1" in exp_ans and "14" in exp_ans

        # Boundaries in last 3 overs (2 fours + 1 six = 3 total)
        r_bnd = await client.post(
            "/api/matches/demo/ask",
            json={"question": "How many boundaries in the last 3 overs?"},
        )
        assert r_bnd.status_code == 200
        assert "3 boundaries" in r_bnd.json()["answer"]

        # Hinglish parameter response
        r_hinglish = await client.post(
            "/api/matches/demo/ask",
            json={"question": "Who is the top scorer?", "language": "hinglish"},
        )
        assert r_hinglish.status_code == 200
        assert "V. Kohli" in r_hinglish.json()["answer"]
        assert "top scorer hain" in r_hinglish.json()["answer"].lower()

        # Hindi parameter response + out-of-bounds refusal
        r_hi = await client.post(
            "/api/matches/demo/ask",
            json={"question": "What is the weather tomorrow?", "language": "hi"},
        )
        assert r_hi.status_code == 200
        assert "उपलब्ध नहीं" in r_hi.json()["answer"]

        # Derived boundary total (fours+sixes = 3) allowed by smart numeric guardrail
        source = {"fours": 2, "sixes": 1, "runs": 16, "over_by_over": [{"runs": 14, "fours": 2, "sixes": 1, "wickets": 0}]}
        assert verify_numbers_grounded("There were 3 boundaries totaling 14 runs.", source) is True
        assert verify_numbers_grounded("There were 77 boundaries today.", source) is False
