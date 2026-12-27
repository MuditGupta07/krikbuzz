from datetime import datetime
from typing import Literal
from pydantic import BaseModel, Field


class SignupRequest(BaseModel):
    email: str = Field(min_length=3, max_length=255)
    password: str = Field(min_length=6, max_length=128)
    name: str = Field(min_length=1, max_length=120)


class LoginRequest(BaseModel):
    email: str = Field(min_length=3, max_length=255)
    password: str = Field(min_length=1, max_length=128)


class UserOut(BaseModel):
    id: str
    email: str
    name: str
    role: str


class AuthResponse(BaseModel):
    token: str
    user: UserOut


class BatterSummaryOut(BaseModel):
    name: str
    runs: int
    balls: int
    fours: int
    sixes: int
    sr: float


class BatterScorecardOut(BatterSummaryOut):
    is_out: bool
    is_striker: bool
    is_non_striker: bool
    dismissal_text: str


class BowlerScorecardOut(BaseModel):
    name: str
    overs: str
    runs: int
    wickets: int
    economy: float
    is_current: bool = False


class ScorecardOut(BaseModel):
    match_id: str | None = None
    title: str | None = None
    team_a: str | None = None
    team_b: str | None = None
    match_cycle: int = 1
    innings: int = 1
    runs: int
    wickets: int
    legal_balls: int
    overs: str
    run_rate: float
    nextOver: int
    extras: int = 0
    overs_remaining: str = "20.0"
    balls_remaining: int = 120
    target: int | None = None
    runs_needed: int | None = None
    required_run_rate: float | None = None
    match_result: str | None = None
    striker: BatterSummaryOut | None = None
    non_striker: BatterSummaryOut | None = None
    current_bowler: BowlerScorecardOut | None = None
    batters: list[BatterScorecardOut] = Field(default_factory=list)
    yet_to_bat: list[str] = Field(default_factory=list)
    bowlers: list[BowlerScorecardOut] = Field(default_factory=list)


class MatchOut(BaseModel):
    id: str
    title: str
    team_a: str
    team_b: str
    status: str
    current_cycle: int
    current_innings: int
    last_seq: int
    nextOver: int
    scorecard: ScorecardOut


class BallOut(BaseModel):
    id: int
    match_id: str
    seq: int
    match_cycle: int
    innings: int
    over_number: int
    ball_in_over: int
    batter: str
    bowler: str
    runs_off_bat: int
    extras: int
    extra_type: Literal["wide", "noball", "bye", "legbye"] | None = None
    is_legal: bool
    is_wicket: bool
    wicket_type: str | None = None
    total_runs: int
    total_wickets: int
    legal_balls: int
    commentary: str | None = None
    created_at: datetime | str


class BallsResponse(BaseModel):
    balls: list[BallOut]


class SimulateBallRequest(BaseModel):
    batter: str | None = None
    bowler: str | None = None
    runs_off_bat: int = Field(default=0, ge=0, le=6)
    extras: int = Field(default=0, ge=0, le=5)
    extra_type: Literal["wide", "noball", "bye", "legbye"] | None = None
    is_wicket: bool = False
    wicket_type: str | None = None


class PredictionCreateRequest(BaseModel):
    innings: int = Field(ge=1, le=2)
    over: int = Field(ge=0, le=19)
    bucket: Literal["0-5", "6-10", "11+"]


class PredictionOut(BaseModel):
    id: int
    match_id: str
    user_id: str
    match_cycle: int
    innings: int
    over: int
    bucket: Literal["0-5", "6-10", "11+"]
    points: int | None = None
    created_at: datetime | str


class LeaderboardEntryOut(BaseModel):
    rank: int
    user_id: str
    name: str
    points: int
    correct_predictions: int
    total_predictions: int


class ChatCreateRequest(BaseModel):
    text: str = Field(min_length=1, max_length=500)


class ChatMessageOut(BaseModel):
    id: int
    match_id: str
    user_id: str
    user_name: str
    text: str
    created_at: datetime | str


class AskRequest(BaseModel):
    question: str = Field(min_length=1, max_length=500)
    language: Literal["en", "hinglish", "hi"] = "en"


class AskResponse(BaseModel):
    answer: str
