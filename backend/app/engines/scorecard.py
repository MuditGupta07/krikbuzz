from dataclasses import dataclass
from typing import Literal, Sequence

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
    target: int | None = None  # Innings 1 total score (chased when runs > target)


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
    target_chased: bool
    next_state: InningsState


@dataclass(frozen=True)
class CreaseState:
    striker: str
    non_striker: str
    next_batter_idx: int
    dismissed: frozenset[str]
    yet_to_bat: tuple[str, ...]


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


def compute_crease_state(
    balls: Sequence,
    lineup: Sequence[str],
) -> CreaseState:
    """
    Deterministically reconstruct striker, non-striker, next_batter_idx,
    dismissed batters, and yet-to-bat list from persisted innings deliveries.
    Swaps strike on odd physical runs and at the end of every legal over.
    """
    roster = list(lineup) if lineup else ["Batter 1", "Batter 2"]
    striker = roster[0]
    non_striker = roster[1] if len(roster) > 1 else ""
    next_idx = min(2, len(roster))
    dismissed: set[str] = set()
    seen: set[str] = {s for s in (striker, non_striker) if s}

    def _next_available_batter() -> str:
        nonlocal next_idx
        while next_idx < len(roster):
            cand = roster[next_idx]
            next_idx += 1
            if cand not in dismissed and cand not in (striker, non_striker):
                seen.add(cand)
                return cand
        return ""

    for b in balls:
        batter = getattr(b, "batter", "") or striker
        is_wicket = bool(getattr(b, "is_wicket", False))
        is_legal = bool(getattr(b, "is_legal", True))
        legal_balls = int(getattr(b, "legal_balls", 0))
        runs_off_bat = int(getattr(b, "runs_off_bat", 0))
        extras = int(getattr(b, "extras", 0))
        extra_type = getattr(b, "extra_type", None)

        if batter:
            seen.add(batter)
            # Keep active striker aligned if an admin /simulate overrides batter
            if batter not in dismissed and batter != striker and batter != non_striker:
                striker = batter

        if is_wicket:
            if batter:
                dismissed.add(batter)
            replacement = _next_available_batter()
            if batter == non_striker:
                non_striker = replacement
            else:
                striker = replacement
        else:
            physical_runs = runs_off_bat + (
                extras if extra_type in ("bye", "legbye") else 0
            )
            if physical_runs % 2 == 1:
                striker, non_striker = non_striker, striker

        if is_legal and legal_balls > 0 and legal_balls % 6 == 0:
            striker, non_striker = non_striker, striker

    yet_to_bat = tuple(
        name
        for name in roster[next_idx:]
        if name not in dismissed and name not in (striker, non_striker)
    )

    return CreaseState(
        striker=striker,
        non_striker=non_striker,
        next_batter_idx=next_idx,
        dismissed=frozenset(dismissed),
        yet_to_bat=yet_to_bat,
    )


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
    target_chased = (
        state.innings == 2
        and state.target is not None
        and new_total_runs > state.target
    )
    innings_completed = (
        target_chased
        or (new_legal_balls >= MAX_LEGAL_BALLS)
        or (new_total_wickets >= MAX_WICKETS)
    )

    if innings_completed:
        if state.innings == 1:
            next_state = InningsState(
                match_cycle=state.match_cycle,
                innings=2,
                runs=0,
                wickets=0,
                legal_balls=0,
                target=new_total_runs,
            )
        else:
            next_state = InningsState(
                match_cycle=state.match_cycle + 1,
                innings=1,
                runs=0,
                wickets=0,
                legal_balls=0,
                target=None,
            )
    else:
        next_state = InningsState(
            match_cycle=state.match_cycle,
            innings=state.innings,
            runs=new_total_runs,
            wickets=new_total_wickets,
            legal_balls=new_legal_balls,
            target=state.target,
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
        target_chased=target_chased,
        next_state=next_state,
    )
