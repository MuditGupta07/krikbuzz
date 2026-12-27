"""
Standalone live-deployment verification script for Krikbuzz Live.

Usage:
    python backend/tests/test_live_deploy.py https://krikbuzz-l9yy.onrender.com
"""

import asyncio
import json
import os
import sys
import time
from urllib.parse import urlparse

import httpx
import websockets

ADMIN_EMAIL = os.getenv("ADMIN_EMAIL", "admin@krikbuzz.live")
ADMIN_PASSWORD = os.getenv("ADMIN_PASSWORD", "Admin@1234")
FAN_EMAIL = os.getenv("FAN_EMAIL", "fan@krikbuzz.live")
FAN_PASSWORD = os.getenv("FAN_PASSWORD", "Fan@1234")


def _build_ws_base(http_url: str) -> str:
    parsed = urlparse(http_url)
    scheme = "wss" if parsed.scheme == "https" else "ws"
    return f"{scheme}://{parsed.netloc}"


async def run_verification(base_url: str) -> None:
    base_url = base_url.rstrip("/")
    ws_base = _build_ws_base(base_url)
    print(f"Verifying live deployment at {base_url} (WS: {ws_base})")

    async with httpx.AsyncClient(base_url=base_url, timeout=30.0) as client:
        # 1. Health
        r_health = await client.get("/api/health")
        assert r_health.status_code == 200, f"/api/health -> {r_health.status_code}"
        assert r_health.json() == {"status": "ok"}, f"Unexpected health body: {r_health.json()}"
        print("[PASS] 1. GET /api/health -> 200 {'status': 'ok'}")

        # 2. Login for fan and admin
        r_fan = await client.post(
            "/api/auth/login",
            json={"email": FAN_EMAIL, "password": FAN_PASSWORD},
        )
        assert r_fan.status_code == 200, f"Fan login failed: {r_fan.status_code} {r_fan.text}"
        fan_token = r_fan.json()["token"]
        assert r_fan.json()["user"]["role"] == "fan"

        r_admin = await client.post(
            "/api/auth/login",
            json={"email": ADMIN_EMAIL, "password": ADMIN_PASSWORD},
        )
        assert r_admin.status_code == 200, f"Admin login failed: {r_admin.status_code} {r_admin.text}"
        admin_token = r_admin.json()["token"]
        assert r_admin.json()["user"]["role"] == "admin"
        print("[PASS] 2. POST /api/auth/login succeeded for fan and admin")

        # 3. GET /api/matches & /api/matches/demo/balls?since=0
        r_matches = await client.get("/api/matches")
        assert r_matches.status_code == 200, f"/api/matches -> {r_matches.status_code}"
        matches = r_matches.json()
        demo = next((m for m in matches if m["id"] == "demo"), None)
        assert demo is not None, "Missing 'demo' match in GET /api/matches"

        r_balls = await client.get("/api/matches/demo/balls?since=0")
        assert r_balls.status_code == 200, f"/balls -> {r_balls.status_code}"
        balls = r_balls.json()["balls"]
        seqs = [b["seq"] for b in balls]
        assert seqs == sorted(seqs), "Balls returned from /balls?since=0 are not ordered ASC"
        print(f"[PASS] 3. GET /api/matches & /balls?since=0 ({len(balls)} balls, last_seq={demo['last_seq']})")

        # 4. Simulate RBAC (fan -> 403, admin -> 200)
        r_fan_sim = await client.post(
            "/api/matches/demo/simulate",
            headers={"Authorization": f"Bearer {fan_token}"},
        )
        assert r_fan_sim.status_code == 403, f"Expected 403 for fan simulate, got {r_fan_sim.status_code}"

        r_admin_sim_1 = await client.post(
            "/api/matches/demo/simulate",
            headers={"Authorization": f"Bearer {admin_token}"},
            json={"runs_off_bat": 4},
        )
        assert r_admin_sim_1.status_code == 200, f"Admin simulate failed: {r_admin_sim_1.status_code}"
        r_admin_sim_2 = await client.post(
            "/api/matches/demo/simulate",
            headers={"Authorization": f"Bearer {admin_token}"},
            json={"runs_off_bat": 1},
        )
        assert r_admin_sim_2.status_code == 200
        seq_1 = r_admin_sim_1.json()["seq"]
        seq_2 = r_admin_sim_2.json()["seq"]
        assert seq_2 > seq_1
        print(f"[PASS] 4. POST /api/matches/demo/simulate RBAC (fan=403, admin=200, seq={seq_1},{seq_2})")

        # 5. Reconnect replay ordering (zero gaps / zero duplicates) + 50-concurrent-client WSS fan-out
        replay_since = max(0, seq_1 - 1)
        async with websockets.connect(
            f"{ws_base}/ws?matchId=demo&since={replay_since}",
            open_timeout=15,
        ) as ws:
            replayed_seqs = []
            deadline = time.monotonic() + 5.0
            while time.monotonic() < deadline and seq_2 not in replayed_seqs:
                remaining = max(0.1, deadline - time.monotonic())
                raw = await asyncio.wait_for(ws.recv(), timeout=remaining)
                msg = json.loads(raw)
                if msg.get("type") == "ball":
                    replayed_seqs.append(msg["seq"])

            assert replayed_seqs == sorted(set(replayed_seqs)), f"Duplicate/unordered replay: {replayed_seqs}"
            assert all(s > replay_since for s in replayed_seqs), f"Unexpected seq <= {replay_since}"
            for expected in range(seq_1, seq_2 + 1):
                assert expected in replayed_seqs, f"Gap in replay: missing seq {expected} in {replayed_seqs}"
            current_since = replayed_seqs[-1]
        print(f"[PASS] 5a. WSS reconnect replay ordered with zero gaps/dups (since={replay_since} -> {replayed_seqs})")

        # 50-concurrent-client fan-out (<1s)
        conns = await asyncio.gather(
            *[
                websockets.connect(
                    f"{ws_base}/ws?matchId=demo&since={current_since}",
                    open_timeout=20,
                )
                for _ in range(50)
            ]
        )
        try:
            # Brief settle so all 50 connections finish replay handshake
            await asyncio.sleep(0.5)
            t0 = time.perf_counter()
            r_fanout = await client.post(
                "/api/matches/demo/simulate",
                headers={"Authorization": f"Bearer {admin_token}"},
                json={"runs_off_bat": 6},
            )
            assert r_fanout.status_code == 200
            target_seq = r_fanout.json()["seq"]

            async def _wait_for_target(ws_conn):
                while True:
                    msg = json.loads(await asyncio.wait_for(ws_conn.recv(), timeout=5.0))
                    if msg.get("type") == "ball" and msg.get("seq") == target_seq:
                        return msg["seq"]

            received = await asyncio.gather(*[_wait_for_target(c) for c in conns])
            elapsed = time.perf_counter() - t0
            assert len(received) == 50 and all(s == target_seq for s in received)
            assert elapsed < 1.0, f"50-client WSS fan-out took {elapsed:.3f}s (>= 1.0s)"
            print(f"[PASS] 5b. 50-client WSS fan-out received seq={target_seq} in {elapsed:.3f}s (< 1.0s)")
        finally:
            await asyncio.gather(*[c.close() for c in conns], return_exceptions=True)

        # 6. Ask the Match (grounded answer + refusal on out-of-scope)
        r_ask_ok = await client.post(
            "/api/matches/demo/ask",
            json={"question": "What is the current score?"},
        )
        assert r_ask_ok.status_code == 200, f"/ask -> {r_ask_ok.status_code}"
        answer_ok = r_ask_ok.json().get("answer", "")
        assert answer_ok.strip(), "Empty /ask answer"

        r_ask_refuse = await client.post(
            "/api/matches/demo/ask",
            json={"question": "What is the weather forecast tomorrow?"},
        )
        assert r_ask_refuse.status_code == 200
        answer_refuse = r_ask_refuse.json().get("answer", "").lower()
        assert any(
            phrase in answer_refuse
            for phrase in (
                "don't have that information",
                "don't have data",
                "current match data",
                "cannot",
                "only answer",
                "only analyze",
                "no data",
            )
        ), f"Expected out-of-scope refusal, got: {answer_refuse}"
        print("[PASS] 6. POST /api/matches/demo/ask grounded answer & out-of-scope refusal")

    print("\nALL LIVE DEPLOYMENT CHECKS PASSED!")


def main() -> None:
    if len(sys.argv) < 2:
        print("Usage: python backend/tests/test_live_deploy.py <base_url>")
        print("Example: python backend/tests/test_live_deploy.py https://krikbuzz-l9yy.onrender.com")
        sys.exit(2)
    asyncio.run(run_verification(sys.argv[1]))


if __name__ == "__main__":
    main()
