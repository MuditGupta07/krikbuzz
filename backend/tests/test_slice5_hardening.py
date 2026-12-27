import asyncio
import json
import os
import socket
import tempfile
from pathlib import Path
from types import SimpleNamespace

import httpx
import pytest
import pytest_asyncio
import uvicorn
import websockets

from app.config import DEFAULT_JWT_SECRET, get_settings
from app.engines.ai_service import build_deterministic_analyst_answer
from app.engines.moderation import is_locally_abusive
from app.engines.scorecard import (
    DeliveryInput,
    InningsState,
    apply_delivery,
    compute_crease_state,
)
from app.main import verify_production_jwt_secret


def _get_free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def test_crease_tracking_never_reuses_dismissed_batter_and_swaps_strike():
    lineup = ["R. Sharma", "Y. Jaiswal", "V. Kohli", "S. Yadav"]
    balls = [
        # Ball 1: R. Sharma hits 1 -> swaps strike (Y. Jaiswal on strike)
        SimpleNamespace(
            batter="R. Sharma",
            is_wicket=False,
            is_legal=True,
            legal_balls=1,
            runs_off_bat=1,
            extras=0,
            extra_type=None,
        ),
        # Ball 2: Y. Jaiswal OUT -> V. Kohli replaces Y. Jaiswal
        SimpleNamespace(
            batter="Y. Jaiswal",
            is_wicket=True,
            is_legal=True,
            legal_balls=2,
            runs_off_bat=0,
            extras=0,
            extra_type=None,
        ),
    ]
    crease = compute_crease_state(balls, lineup)
    assert "Y. Jaiswal" in crease.dismissed
    assert crease.striker != "Y. Jaiswal"
    assert crease.non_striker != "Y. Jaiswal"
    assert {crease.striker, crease.non_striker} == {"R. Sharma", "V. Kohli"}
    assert crease.yet_to_bat == ("S. Yadav",)

    # Simulate end of over (legal_balls=6) -> strike swaps
    balls.append(
        SimpleNamespace(
            batter=crease.striker,
            is_wicket=False,
            is_legal=True,
            legal_balls=6,
            runs_off_bat=0,
            extras=0,
            extra_type=None,
        )
    )
    crease_after_over = compute_crease_state(balls, lineup)
    assert crease_after_over.striker == crease.non_striker
    assert crease_after_over.non_striker == crease.striker


def test_innings2_target_chase_ends_immediately():
    state = InningsState(
        match_cycle=1,
        innings=2,
        runs=98,
        wickets=3,
        legal_balls=70,
        target=100,  # Innings 1 total = 100 -> chasing team wins at 101+
    )
    # 2 runs ties (100) -> continues
    tie_res = apply_delivery(state, DeliveryInput(runs_off_bat=2))
    assert tie_res.total_runs == 100
    assert tie_res.target_chased is False
    assert tie_res.innings_completed is False

    # 1 more run (101 > 100) -> innings immediately complete!
    win_res = apply_delivery(tie_res.next_state, DeliveryInput(runs_off_bat=1))
    assert win_res.total_runs == 101
    assert win_res.target_chased is True
    assert win_res.innings_completed is True
    assert win_res.next_state.match_cycle == 2
    assert win_res.next_state.innings == 1


def test_ask_average_unknown_player_and_single_player_stats():
    stats = {
        "total_deliveries": 10,
        "runs": 28,
        "wickets": 2,
        "overs": "1.4",
        "run_rate": 16.8,
        "extras": 1,
        "fours": 3,
        "sixes": 2,
        "batters": {
            "R. Sharma": {
                "runs": 18,
                "balls": 6,
                "fours": 1,
                "sixes": 2,
                "strike_rate": 300.0,
                "out": False,
                "dismissal": "not out",
            },
            "V. Kohli": {
                "runs": 9,
                "balls": 4,
                "fours": 2,
                "sixes": 0,
                "strike_rate": 225.0,
                "out": True,
                "dismissal": "bowled b M. Starc",
            },
        },
        "bowlers": {
            "M. Starc": {
                "runs_conceded": 27,
                "legal_balls": 10,
                "overs": "1.4",
                "wickets": 2,
                "economy": 16.2,
            }
        },
        "over_by_over": [],
        "recent_overs": [],
    }

    # "average" must NOT be blocked by "age"
    avg_ans = build_deterministic_analyst_answer("What is the team average?", stats)
    assert "not have" not in avg_ans.lower()
    assert "14.0" in avg_ans or "14" in avg_ans

    # Unknown player ("MS Dhoni") must be explicitly refused
    dhoni_ans = build_deterministic_analyst_answer("How many runs did MS Dhoni score?", stats)
    assert "not in the current match" in dhoni_ans.lower()

    # Single-player stat query returns that player's stats specifically
    sharma_ans = build_deterministic_analyst_answer("How many sixes has Sharma hit?", stats)
    assert "R. Sharma" in sharma_ans
    assert "2" in sharma_ans


def test_moderation_false_positives_and_obfuscated_slurs():
    # Benign names / words MUST be allowed
    assert is_locally_abusive("Great bowling Shitij!") is False
    assert is_locally_abusive("The crowd lauded that cover drive") is False
    assert is_locally_abusive("MC Dhoni is a legend") is False

    # Spaced, obfuscated, and Devanagari slurs MUST be blocked
    assert is_locally_abusive("what the f u c k") is True
    assert is_locally_abusive("total chu tiya umpiring") is True
    assert is_locally_abusive("चूतिया खेल") is True


def test_production_jwt_secret_guard(monkeypatch):
    monkeypatch.setenv("ENV", "production")
    monkeypatch.setenv("JWT_SECRET", DEFAULT_JWT_SECRET)
    get_settings.cache_clear()
    with pytest.raises(RuntimeError, match="JWT_SECRET"):
        verify_production_jwt_secret()

    monkeypatch.setenv("JWT_SECRET", "a-strong-random-production-secret-key-987654")
    get_settings.cache_clear()
    verify_production_jwt_secret()  # Should not raise
    monkeypatch.delenv("ENV", raising=False)
    get_settings.cache_clear()


@pytest_asyncio.fixture
async def slice5_server():
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmpdir:
        db_path = Path(tmpdir) / "test_slice5.db"
        os.environ["DATABASE_URL"] = f"sqlite+aiosqlite:///{db_path.as_posix()}"
        os.environ["DEMO_BALL_INTERVAL_SECONDS"] = "60.0"
        os.environ["GROQ_API_KEY"] = ""
        os.environ["GEMINI_API_KEY"] = ""
        get_settings.cache_clear()

        import app.db as db_mod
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
        main_mod.async_session_factory = test_session_factory
        ws_mod.ws_hub._ring_buffers.clear()
        ws_mod.ws_hub._clients.clear()
        sim_mod._match_locks.clear()
        sim_mod._last_match_results.clear()

        async def _noop_sim(stop_event=None):
            if stop_event is not None:
                await stop_event.wait()

        orig_sim = main_mod.run_demo_simulator
        main_mod.run_demo_simulator = _noop_sim

        port = _get_free_port()
        config = uvicorn.Config(main_mod.app, host="127.0.0.1", port=port, log_level="warning")
        server = uvicorn.Server(config)
        task = asyncio.create_task(server.serve())

        base_url = f"http://127.0.0.1:{port}"
        ws_url = f"ws://127.0.0.1:{port}"

        async with httpx.AsyncClient(base_url=base_url) as client:
            for _ in range(50):
                try:
                    if (await client.get("/api/health")).status_code == 200:
                        break
                except Exception:
                    pass
                await asyncio.sleep(0.05)

        try:
            yield base_url, ws_url, test_session_factory
        finally:
            server.should_exit = True
            await task
            main_mod.run_demo_simulator = orig_sim
            await test_engine.dispose()


@pytest.mark.asyncio
async def test_capped_since_zero_replay_and_full_scorecard_endpoint(slice5_server):
    base_url, ws_url, session_factory = slice5_server

    # Directly seed 180 balls quickly into DB to test capping without 180 HTTP calls
    from app.models import Ball, Match
    from sqlalchemy import update

    async with session_factory() as db:
        for i in range(1, 181):
            db.add(
                Ball(
                    match_id="demo",
                    seq=i,
                    match_cycle=1,
                    innings=1,
                    over_number=(i - 1) // 6,
                    ball_in_over=((i - 1) % 6) + 1,
                    batter="R. Sharma" if i % 2 == 1 else "Y. Jaiswal",
                    bowler="M. Starc",
                    runs_off_bat=1,
                    extras=0,
                    is_legal=True,
                    is_wicket=False,
                    total_runs=i,
                    total_wickets=0,
                    legal_balls=i,
                )
            )
        await db.execute(update(Match).where(Match.id == "demo").values(last_seq=180))
        await db.commit()

    async with httpx.AsyncClient(base_url=base_url) as client:
        # REST /balls?since=0 caps at 150 latest balls (31..180)
        r_balls = await client.get("/api/matches/demo/balls?since=0")
        assert r_balls.status_code == 200
        balls = r_balls.json()["balls"]
        assert len(balls) == 150
        assert balls[0]["seq"] == 31
        assert balls[-1]["seq"] == 180

        # WS with omitted since caps at last 100 balls (81..180)
        async with websockets.connect(f"{ws_url}/ws?matchId=demo") as ws:
            first_msg = json.loads(await asyncio.wait_for(ws.recv(), timeout=2.0))
            assert first_msg["type"] == "ball"
            assert first_msg["seq"] == 81

        # GET /api/matches/demo & /api/matches/demo/scorecard return full scorecard payload
        r_sc = await client.get("/api/matches/demo/scorecard")
        assert r_sc.status_code == 200
        sc = r_sc.json()
        assert sc["striker"] is not None
        assert sc["non_striker"] is not None
        assert sc["current_bowler"]["name"] == "M. Starc"
        assert len(sc["batters"]) >= 2
        assert len(sc["yet_to_bat"]) >= 1
        assert len(sc["bowlers"]) >= 1
        assert "overs_remaining" in sc and "balls_remaining" in sc

        r_m = await client.get("/api/matches/demo")
        assert r_m.status_code == 200
        assert r_m.json()["scorecard"]["current_bowler"]["name"] == "M. Starc"
