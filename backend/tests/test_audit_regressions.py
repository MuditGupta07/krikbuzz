from app.engines.ai_service import build_deterministic_analyst_answer
from app.config import Settings

STATS = {"total_deliveries": 5, "runs": 27, "wickets": 1, "overs": "3.1", "run_rate": 8.53,
         "extras": 1, "batters": {}, "bowlers": {},
         "chase": {"target": 185, "runs_needed": 158, "balls_remaining": 101, "required_run_rate": 9.39}}


def test_unknown_batter_is_not_answered_with_team_score():
    answer = build_deterministic_analyst_answer("How many runs has Jos Buttler scored?", STATS)
    assert answer == "That player is not in the current match."


def test_target_is_answered_from_chase_data():
    assert "185" in build_deterministic_analyst_answer("What is the target?", STATS)


def test_ball_interval_is_safely_under_three_seconds():
    assert Settings.model_fields["DEMO_BALL_INTERVAL_SECONDS"].default < 3.0
