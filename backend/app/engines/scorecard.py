from dataclasses import dataclass
from typing import Literal

ExtraType = Literal["wide", "noball", "bye", "legbye"] | None

MAX_OVERS = 20
MAX_LEGAL_BALLS = MAX_OVERS * 6
MAX_WICKETS = 10


@dataclass(frozen=True)
class InningsState:
    match_cycle: int = 1
    innings: int = 1
    runs: int = 0
    wickets: int = 0
    legal_balls: int = 0


@dataclass(frozen=True)
class DeliveryInput:
    batter: str = "Batter"
    bowler: str = "Bowler"
    runs_off_bat: int = 0
    extras: int = 0
    extra_type: ExtraType = None
    is_wicket: bool = False
    wicket_type: str | None = None


@dataclass(frozen=True)
class DeliveryResult:
    over_number: int
    ball_in_over: int
    runs_off_bat: int
    extras: int
    extra_type: ExtraType
    is_legal: bool
    is_wicket: bool
    wicket_type: str | None
    total_runs: int
    total_wickets: int
    legal_balls: int
    over_completed: bool
    innings_completed: bool
    next_state: InningsState


def format_overs(legal_balls: int) -> str:
    if legal_balls < 0:
        raise ValueError("legal_balls cannot be negative")
    return f"{legal_balls // 6}.{legal_balls % 6}"


def compute_run_rate(runs: int, legal_balls: int) -> float:
    if legal_balls <= 0:
        return 0.0
    return round((runs * 6) / legal_balls, 2)


def compute_next_over(legal_balls: int) -> int:
    """Return the 0-indexed over_number of the next unstarted over."""
    if legal_balls <= 0:
        return 0
    return (legal_balls + 5) // 6


def apply_delivery(state: InningsState, delivery: DeliveryInput) -> DeliveryResult:
    """Pure state transition for a single cricket delivery."""
    is_legal = delivery.extra_type not in ("wide", "noball")

    if delivery.extra_type in ("wide", "noball"):
        actual_extras = max(1, delivery.extras)
    else:
        actual_extras = max(0, delivery.extras)

    runs_off_bat = max(0, delivery.runs_off_bat)
    over_number = state.legal_balls // 6
    ball_in_over = (state.legal_balls % 6) + 1

    new_legal_balls = state.legal_balls + (1 if is_legal else 0)
    new_total_runs = state.runs + runs_off_bat + actual_extras
    new_total_wickets = min(
        MAX_WICKETS, state.wickets + (1 if delivery.is_wicket else 0)
    )

    over_completed = is_legal and (new_legal_balls % 6 == 0)
    innings_completed = (new_legal_balls >= MAX_LEGAL_BALLS) or (
        new_total_wickets >= MAX_WICKETS
    )

    if innings_completed:
        if state.innings == 1:
            next_state = InningsState(
                match_cycle=state.match_cycle,
                innings=2,
                runs=0,
                wickets=0,
                legal_balls=0,
            )
        else:
            next_state = InningsState(
                match_cycle=state.match_cycle + 1,
                innings=1,
                runs=0,
                wickets=0,
                legal_balls=0,
            )
    else:
        next_state = InningsState(
            match_cycle=state.match_cycle,
            innings=state.innings,
            runs=new_total_runs,
            wickets=new_total_wickets,
            legal_balls=new_legal_balls,
        )

    return DeliveryResult(
        over_number=over_number,
        ball_in_over=ball_in_over,
        runs_off_bat=runs_off_bat,
        extras=actual_extras,
        extra_type=delivery.extra_type,
        is_legal=is_legal,
        is_wicket=delivery.is_wicket,
        wicket_type=delivery.wicket_type if delivery.is_wicket else None,
        total_runs=new_total_runs,
        total_wickets=new_total_wickets,
        legal_balls=new_legal_balls,
        over_completed=over_completed,
        innings_completed=innings_completed,
        next_state=next_state,
    )
