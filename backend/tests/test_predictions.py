import pytest

from app.engines.predictions import bucket_for_runs, score_prediction


def test_bucket_for_runs():
    assert bucket_for_runs(0) == "0-5"
    assert bucket_for_runs(5) == "0-5"
    assert bucket_for_runs(6) == "6-10"
    assert bucket_for_runs(10) == "6-10"
    assert bucket_for_runs(11) == "11+"
    assert bucket_for_runs(36) == "11+"


def test_score_prediction_exact_adjacent_and_miss():
    # Exact = 10
    assert score_prediction("0-5", "0-5") == 10
    assert score_prediction("6-10", "6-10") == 10
    assert score_prediction("11+", "11+") == 10

    # Adjacent = 3
    assert score_prediction("0-5", "6-10") == 3
    assert score_prediction("6-10", "0-5") == 3
    assert score_prediction("6-10", "11+") == 3
    assert score_prediction("11+", "6-10") == 3

    # Far = 0
    assert score_prediction("0-5", "11+") == 0
    assert score_prediction("11+", "0-5") == 0


def test_score_prediction_rejects_invalid_bucket():
    with pytest.raises(ValueError):
        score_prediction("invalid", "0-5")
    with pytest.raises(ValueError):
        score_prediction("0-5", "20+")
