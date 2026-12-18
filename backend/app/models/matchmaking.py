from datetime import date, datetime
from typing import Annotated, Literal, Self
from uuid import UUID

from pydantic import BaseModel, Field, StringConstraints, model_validator

from app.models.match import TEAM_SIZE_BY_TYPE, MatchStatus, MatchType


class LockedPairCreate(BaseModel):
    session_id: UUID
    player_a_id: UUID
    player_b_id: UUID

    @model_validator(mode="after")
    def _validate_distinct(self) -> Self:
        if self.player_a_id == self.player_b_id:
            raise ValueError("a player cannot be locked with themselves")
        return self


class LockedPair(BaseModel):
    id: UUID
    session_id: UUID
    player_a_id: UUID
    player_b_id: UUID
    created_at: datetime


class PairingSuggestion(BaseModel):
    group_no: int
    team1_player_ids: list[UUID]
    team2_player_ids: list[UUID]
    elo_balance_score: float
    fairness_penalty: float


class MatchmakingSuggestionResponse(BaseModel):
    suggestions: list[PairingSuggestion]
    waiting_player_ids: list[UUID]


class MatchmakingConfirmRequest(BaseModel):
    session_id: UUID
    type: MatchType
    team1_player_ids: list[UUID]
    team2_player_ids: list[UUID]
    status: Literal["queued", "in_progress"] = "in_progress"
    """"queued" lets an admin pre-build the next pairing — including
    players still mid-match — without starting it yet; promoted to
    in_progress only via the separate /matches/{id}/start action."""
    court: str | None = None

    @model_validator(mode="after")
    def _validate_team_sizes(self) -> Self:
        expected = TEAM_SIZE_BY_TYPE[self.type]
        if len(self.team1_player_ids) != expected or len(self.team2_player_ids) != expected:
            raise ValueError(f"match type '{self.type}' requires {expected} player(s) per team")
        return self

    @model_validator(mode="after")
    def _validate_no_duplicate_players(self) -> Self:
        all_ids = self.team1_player_ids + self.team2_player_ids
        if len(set(all_ids)) != len(all_ids):
            raise ValueError("a player cannot appear more than once across team1/team2")
        return self


class MatchmakingMoveRequest(BaseModel):
    """Moves a queued match one place earlier or later in the queue."""

    direction: Literal["up", "down"]


class MatchmakingSwapRequest(BaseModel):
    """Two players change places. At least one is in a queued match; the other
    is in a queued match too (the same one or another), or is waiting."""

    session_id: UUID
    player_a_id: UUID
    player_b_id: UUID


class MatchmakingEditRequest(BaseModel):
    """Amends an already-queued pairing in place. Deliberately has no
    `status` and no `session_id` — both are read off the match being
    edited, so an edit can never move a match to another session or start
    it; starting stays the separate /matches/{id}/start action.

    Team sizes aren't checked here: they depend on the match's own `type`,
    which only the router knows once it has fetched the row."""

    team1_player_ids: list[UUID]
    team2_player_ids: list[UUID]
    court: str | None = None

    @model_validator(mode="after")
    def _validate_no_duplicate_players(self) -> Self:
        all_ids = self.team1_player_ids + self.team2_player_ids
        if len(set(all_ids)) != len(all_ids):
            raise ValueError("a player cannot appear more than once across team1/team2")
        return self


class QueueEntry(BaseModel):
    match_id: UUID
    team1_player_ids: list[UUID]
    team2_player_ids: list[UUID]
    status: MatchStatus
    court: str | None = None
    match_no: int | None = None
    # Started or paired by the autopilot (db/migrations/0057): the 🤖 tag.
    autopilot: bool = False
    # in_progress only: when it went on court, for "เล่นมา 31 นาที".
    started_at: datetime | None = None


class WaitingEntry(BaseModel):
    player_id: UUID
    queue_position: int
    estimated_wait_minutes: float


class PairTonight(BaseModel):
    """How often two players have been partners and opponents tonight, so
    the admin sees a repeat before confirming one (suggested or edited)."""

    player_a_id: UUID
    player_b_id: UUID
    teammates: int
    opponents: int


class PausedEntry(BaseModel):
    """A member resting: checked in, left out of pairings until resumed."""

    player_id: UUID
    paused_at: datetime


class MatchmakingQueueResponse(BaseModel):
    in_progress: list[QueueEntry]
    queued: list[QueueEntry] = []
    suggestions: list[PairingSuggestion]
    waiting: list[WaitingEntry]
    avg_match_duration_minutes: float
    locked_pairs: list[LockedPair] = []
    pairs_tonight: list[PairTonight] = []
    paused: list[PausedEntry] = []


class LiveQueueResponse(BaseModel):
    """Public, read-only view of the current session's queue — self-resolves
    the open session server-side (no session_id from the caller) and reports
    whether one exists at all.

    Carries `queued` (pairings an admin actually confirmed) where the admin
    view carries `suggestions` instead: suggestions are unconfirmed proposals
    that reshuffle on every poll, so showing them to members would keep
    promising matchups that never happen."""

    session_id: UUID | None
    session_date: date | None
    location: str | None
    in_progress: list[QueueEntry]
    queued: list[QueueEntry]
    waiting: list[WaitingEntry]
    avg_match_duration_minutes: float


CourtName = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=12)]


class AutopilotSet(BaseModel):
    """courts None turns the autopilot off; a list turns it on with those
    courts, filled in that order."""

    session_id: UUID
    courts: Annotated[list[CourtName], Field(min_length=1, max_length=12)] | None
    lookahead: Annotated[int, Field(ge=0, le=3)] = 1

    @model_validator(mode="after")
    def _distinct(self) -> Self:
        if self.courts is not None and len(set(self.courts)) != len(self.courts):
            raise ValueError("ชื่อคอร์ตซ้ำกัน")
        return self


class AutopilotState(BaseModel):
    # None: off.
    courts: list[str] | None
    lookahead: int
    # What the court picker starts from while it's off.
    suggested_courts: list[str]
