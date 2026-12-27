from app.engines.scorecard import (
    DeliveryInput,
    InningsState,
    apply_delivery,
    compute_next_over,
    compute_run_rate,
    format_overs,
)


def test_format_overs_and_run_rate():
    assert format_overs(0) == "0.0"
    assert format_overs(1) == "0.1"
    assert format_overs(6) == "1.0"
    assert format_overs(19) == "3.1"
    assert format_overs(120) == "20.0"

    assert compute_run_rate(0, 0) == 0.0
    assert compute_run_rate(12, 6) == 12.0
    assert compute_run_rate(15, 10) == 9.0


def test_compute_next_over():
    assert compute_next_over(0) == 0
    assert compute_next_over(1) == 1
    assert compute_next_over(5) == 1
    assert compute_next_over(6) == 1
    assert compute_next_over(7) == 2
    assert compute_next_over(12) == 2


def test_legal_delivery_and_over_completion():
    state = InningsState()
    for i in range(5):
        res = apply_delivery(state, DeliveryInput(runs_off_bat=1))
        assert res.is_legal is True
        assert res.over_number == 0
        assert res.ball_in_over == i + 1
        assert res.over_completed is False
        state = res.next_state

    res6 = apply_delivery(state, DeliveryInput(runs_off_bat=4))
    assert res6.over_number == 0
    assert res6.ball_in_over == 6
    assert res6.legal_balls == 6
    assert res6.total_runs == 9
    assert res6.over_completed is True
    assert res6.next_state.legal_balls == 6


def test_wide_and_noball_do_not_advance_legal_balls():
    state = InningsState(runs=10, wickets=1, legal_balls=5)

    wide_res = apply_delivery(state, DeliveryInput(extra_type="wide"))
    assert wide_res.is_legal is False
    assert wide_res.extras == 1
    assert wide_res.total_runs == 11
    assert wide_res.legal_balls == 5
    assert wide_res.over_number == 0
    assert wide_res.ball_in_over == 6
    assert wide_res.over_completed is False

    nb_res = apply_delivery(
        wide_res.next_state, DeliveryInput(runs_off_bat=4, extra_type="noball")
    )
    assert nb_res.is_legal is False
    assert nb_res.extras == 1
    assert nb_res.total_runs == 16
    assert nb_res.legal_balls == 5
    assert nb_res.over_completed is False

    legal_res = apply_delivery(nb_res.next_state, DeliveryInput(runs_off_bat=0))
    assert legal_res.is_legal is True
    assert legal_res.legal_balls == 6
    assert legal_res.over_completed is True


def test_20_over_innings_transition():
    state = InningsState(match_cycle=1, innings=1, runs=180, wickets=4, legal_balls=119)
    res = apply_delivery(state, DeliveryInput(runs_off_bat=6))
    assert res.total_runs == 186
    assert res.legal_balls == 120
    assert res.innings_completed is True
    assert res.next_state == InningsState(
        match_cycle=1, innings=2, runs=0, wickets=0, legal_balls=0, target=186
    )


def test_10_wicket_all_out_and_cycle_rollover():
    state = InningsState(match_cycle=2, innings=2, runs=95, wickets=9, legal_balls=64)
    res = apply_delivery(
        state, DeliveryInput(is_wicket=True, wicket_type="bowled")
    )
    assert res.total_wickets == 10
    assert res.innings_completed is True
    assert res.next_state == InningsState(
        match_cycle=3, innings=1, runs=0, wickets=0, legal_balls=0
    )
