import json
import logging
import os
import tempfile
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app import db as db_mod
from app.config import get_settings
from app.engines import ai_service, moderation
from app.engines.ai_service import (
    DEFAULT_429_COOLDOWN_SECONDS,
    GEMINI_FLASH_LITE_MODEL,
    GROQ_ANALYST_MODEL,
    GROQ_MODERATION_MODEL,
    _call_gemini_text,
    _call_groq_text,
    answer_match_question,
    generate_and_broadcast_commentary,
    is_model_on_cooldown,
    mark_model_rate_limited,
    reset_cooldowns,
    reset_over_buffers,
)
from app.models import Ball, Match


def _make_ball_payload(seq: int, runs: int, over_num: int = 0, ball_in_over: int | None = None) -> dict:
    bio = ball_in_over if ball_in_over is not None else ((seq - 1) % 6) + 1
    return {
        "type": "ball",
        "match_id": "demo",
        "seq": seq,
        "match_cycle": 1,
        "innings": 1,
        "over_number": over_num,
        "ball_in_over": bio,
        "batter": "R. Sharma",
        "bowler": "M. Starc",
        "runs_off_bat": runs,
        "extras": 0,
        "extra_type": None,
        "is_legal": True,
        "is_wicket": False,
        "wicket_type": None,
        "total_runs": seq * runs,
        "total_wickets": 0,
        "legal_balls": bio,
        "overs": f"{over_num}.{bio}",
    }


def test_retired_gemini_models_removed():
    ai_src = Path(ai_service.__file__).read_text(encoding="utf-8")
    mod_src = Path(moderation.__file__).read_text(encoding="utf-8")
    for forbidden in ("gemini-2.0-flash", "gemini-2.5-flash"):
        assert forbidden not in ai_src, f"Found retired {forbidden} in ai_service.py"
        assert forbidden not in mod_src, f"Found retired {forbidden} in moderation.py"
    assert GEMINI_FLASH_LITE_MODEL == "gemini-3.1-flash-lite"


@pytest.mark.asyncio
async def test_batched_over_commentary_and_per_ball_validation():
    reset_cooldowns()
    reset_over_buffers()

    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmpdir:
        db_path = Path(tmpdir) / "test_batch.db"
        eng = db_mod.build_engine(f"sqlite+aiosqlite:///{db_path.as_posix()}")
        factory = async_sessionmaker(bind=eng, class_=AsyncSession, expire_on_commit=False)

        async with eng.begin() as conn:
            await conn.run_sync(db_mod.Base.metadata.create_all)

        async with factory() as db:
            db.add(Match(id="demo", title="IND vs AUS", team_a="IND", team_b="AUS"))
            for seq in range(1, 7):
                db.add(
                    Ball(
                        match_id="demo",
                        seq=seq,
                        match_cycle=1,
                        innings=1,
                        over_number=0,
                        ball_in_over=seq,
                        batter="R. Sharma",
                        bowler="M. Starc",
                        runs_off_bat=4 if seq == 1 else 1,
                        extras=0,
                        is_legal=True,
                        is_wicket=False,
                        total_runs=seq,
                        total_wickets=0,
                        legal_balls=seq,
                    )
                )
            await db.commit()

        os.environ["GEMINI_API_KEY"] = "fake-gemini-key"
        get_settings.cache_clear()

        # seq 1 valid, seq 2 hallucinated number (999) -> rejected, seq 3..6 valid
        mocked_reply = json.dumps(
            {
                "1": "Boom! R. Sharma hammers M. Starc for 4!",
                "2": "R. Sharma smashed 999 runs off that ball!",
                "3": "Clean single by R. Sharma off M. Starc.",
                "4": "Worked into the gap for 1 run.",
                "5": "Tidy ball from M. Starc, 1 run taken.",
                "6": "End of over 0.6, R. Sharma rotates strike for 1.",
            }
        )

        broadcasts: list[dict] = []
        mock_gemini = AsyncMock(return_value=mocked_reply)
        with (
            patch.object(ai_service, "_call_gemini_text", mock_gemini),
            patch.object(ai_service.ws_hub, "active_client_count", return_value=2),
            patch.object(ai_service.ws_hub, "broadcast", side_effect=lambda _m, msg: broadcasts.append(msg)),
        ):
            # Balls 1..5: immediate templates, ZERO LLM calls
            for seq in range(1, 6):
                payload = _make_ball_payload(seq, runs=4 if seq == 1 else 1)
                await generate_and_broadcast_commentary(
                    payload,
                    session_factory=factory,
                    over_completed=False,
                    innings_completed=False,
                )
            assert mock_gemini.call_count == 0
            assert len(broadcasts) == 5  # 5 immediate template broadcasts

            # Ball 6: triggers EXACTLY ONE batched LLM call
            await generate_and_broadcast_commentary(
                _make_ball_payload(6, runs=1),
                session_factory=factory,
                over_completed=True,
                innings_completed=False,
            )
            assert mock_gemini.call_count == 1
            # 1 immediate template for seq 6 + 5 valid AI replacements (seq 2 rejected!)
            assert len(broadcasts) == 5 + 1 + 5

        async with factory() as db:
            rows = (
                await db.execute(select(Ball).where(Ball.match_id == "demo").order_by(Ball.seq.asc()))
            ).scalars().all()
            by_seq = {r.seq: r.commentary for r in rows}

        assert by_seq[1] == "Boom! R. Sharma hammers M. Starc for 4!"
        assert "999" not in (by_seq[2] or "")  # Kept deterministic template!
        assert by_seq[3] == "Clean single by R. Sharma off M. Starc."

        os.environ["GEMINI_API_KEY"] = ""
        get_settings.cache_clear()
        await eng.dispose()


@pytest.mark.asyncio
async def test_batched_commentary_malformed_reply_keeps_templates():
    reset_cooldowns()
    reset_over_buffers()

    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmpdir:
        db_path = Path(tmpdir) / "test_malformed.db"
        eng = db_mod.build_engine(f"sqlite+aiosqlite:///{db_path.as_posix()}")
        factory = async_sessionmaker(bind=eng, class_=AsyncSession, expire_on_commit=False)

        async with eng.begin() as conn:
            await conn.run_sync(db_mod.Base.metadata.create_all)

        async with factory() as db:
            db.add(Match(id="demo", title="IND vs AUS", team_a="IND", team_b="AUS"))
            for seq in range(1, 3):
                db.add(
                    Ball(
                        match_id="demo",
                        seq=seq,
                        match_cycle=1,
                        innings=1,
                        over_number=0,
                        ball_in_over=seq,
                        batter="R. Sharma",
                        bowler="M. Starc",
                        runs_off_bat=2,
                        extras=0,
                        is_legal=True,
                        is_wicket=False,
                        total_runs=seq * 2,
                        total_wickets=0,
                        legal_balls=seq,
                    )
                )
            await db.commit()

        os.environ["GEMINI_API_KEY"] = "fake-gemini-key"
        get_settings.cache_clear()

        mock_gemini = AsyncMock(return_value="sorry I cannot output json right now {{{bad")
        with (
            patch.object(ai_service, "_call_gemini_text", mock_gemini),
            patch.object(ai_service.ws_hub, "active_client_count", return_value=1),
        ):
            await generate_and_broadcast_commentary(
                _make_ball_payload(1, runs=2),
                session_factory=factory,
                over_completed=False,
            )
            await generate_and_broadcast_commentary(
                _make_ball_payload(2, runs=2),
                session_factory=factory,
                over_completed=False,
                innings_completed=True,
            )

        assert mock_gemini.call_count == 1
        async with factory() as db:
            rows = (
                await db.execute(select(Ball).where(Ball.match_id == "demo").order_by(Ball.seq.asc()))
            ).scalars().all()
            assert all(r.commentary and "M. Starc" in r.commentary for r in rows)

        os.environ["GEMINI_API_KEY"] = ""
        get_settings.cache_clear()
        await eng.dispose()


@pytest.mark.asyncio
async def test_per_model_429_cooldown_retry_after_and_isolation(caplog):
    reset_cooldowns()
    os.environ["GROQ_API_KEY"] = "fake-groq-key"
    os.environ["GEMINI_API_KEY"] = "fake-gemini-key"
    get_settings.cache_clear()

    # 1. Retry-After header honored, cooldown isolates only that model, logs once
    with caplog.at_level(logging.WARNING, logger="krikbuzz.ai"):
        d1 = mark_model_rate_limited(GROQ_ANALYST_MODEL, "120")
        d2 = mark_model_rate_limited(GROQ_ANALYST_MODEL, "120")
    assert d1 == 120.0
    assert d2 == 120.0
    assert is_model_on_cooldown(GROQ_ANALYST_MODEL) is True
    assert is_model_on_cooldown(GROQ_MODERATION_MODEL) is False
    assert is_model_on_cooldown(GEMINI_FLASH_LITE_MODEL) is False
    cooldown_logs = [r for r in caplog.records if "cooling down" in r.message]
    assert len(cooldown_logs) == 1

    # 2. Missing Retry-After defaults to 5 minutes (300s)
    reset_cooldowns()
    assert mark_model_rate_limited(GEMINI_FLASH_LITE_MODEL, None) == DEFAULT_429_COOLDOWN_SECONDS

    # 3. During cooldown, HTTP client is never invoked for the cooled model
    mock_resp_429 = MagicMock(status_code=429, headers={"retry-after": "90"}, text="rate limited")
    mock_post = AsyncMock(return_value=mock_resp_429)
    reset_cooldowns()
    with patch("app.engines.ai_service.httpx.AsyncClient") as mock_client_cls:
        instance = AsyncMock()
        instance.post = mock_post
        mock_client_cls.return_value.__aenter__.return_value = instance

        res1 = await _call_groq_text("hello", timeout=2.0, model=GROQ_ANALYST_MODEL)
        res2 = await _call_groq_text("hello again", timeout=2.0, model=GROQ_ANALYST_MODEL)
        assert res1 is None
        assert res2 is None
        assert mock_post.call_count == 1  # 2nd call skipped due to cooldown!

    # 4. Ask falls back to gemini-3.1-flash-lite when openai/gpt-oss-120b is cooled down
    mock_gemini_ok = MagicMock(
        status_code=200,
        headers={},
        json=lambda: {
            "candidates": [{"content": {"parts": [{"text": "Score is 0/0 in 0.0 overs."}]}}]
        },
    )
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmpdir:
        db_path = Path(tmpdir) / "test_ask_fallback.db"
        eng = db_mod.build_engine(f"sqlite+aiosqlite:///{db_path.as_posix()}")
        factory = async_sessionmaker(bind=eng, class_=AsyncSession, expire_on_commit=False)
        async with eng.begin() as conn:
            await conn.run_sync(db_mod.Base.metadata.create_all)
        async with factory() as db:
            db.add(Match(id="demo", title="IND vs AUS", team_a="IND", team_b="AUS"))
            await db.commit()

        with (
            patch("app.engines.ai_service.httpx.AsyncClient") as mock_client_cls,
        ):
            mock_gemini_post = AsyncMock(return_value=mock_gemini_ok)
            instance = AsyncMock()
            instance.post = mock_gemini_post
            mock_client_cls.return_value.__aenter__.return_value = instance

            async with factory() as db:
                ans = await answer_match_question(db, "demo", "What is the score?")
            assert "0/0" in ans["answer"]
            called_url = mock_gemini_post.call_args.args[0]
            assert GEMINI_FLASH_LITE_MODEL in called_url
            sent_body = mock_gemini_post.call_args.kwargs["json"]
            assert sent_body["generationConfig"]["thinkingConfig"]["thinkingLevel"] == "minimal"

        await eng.dispose()

    os.environ["GROQ_API_KEY"] = ""
    os.environ["GEMINI_API_KEY"] = ""
    get_settings.cache_clear()
    reset_cooldowns()
