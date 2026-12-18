"""A member's own match in LINE: the card on the LINE home that lets anyone
in the match record its result (db/migrations/0056)."""

from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel

Outcome = Literal["win", "draw", "lose"]


class LineMatchPlayer(BaseModel):
    id: UUID
    nickname: str
    avatar_url: str | None = None


class EloMove(BaseModel):
    """What one outcome moves each side by — the same for both players of a
    team, so a side is one number."""

    mine: int
    theirs: int


class LineMatch(BaseModel):
    match_id: UUID
    match_no: int | None = None
    court: str | None = None
    status: Literal["queued", "in_progress", "completed"]
    # When the admin pressed เริ่มแข่ง (the match's last write before its
    # result), for "เล่นมา 12 นาที".
    started_at: datetime
    # Their own side first, them first within it.
    mates: list[LineMatchPlayer]
    opponents: list[LineMatchPlayer]
    # in_progress only: the ELO each button would move, worded from their side.
    preview: dict[Outcome, EloMove] | None = None
    # completed only: how it went for their side, and what it moved.
    outcome: Outcome | None = None
    my_delta: int | None = None
    my_elo: int
    reported_by_name: str | None = None
    reported_by_me: bool = False
    reported_at: datetime | None = None
    flagged_by_me: bool = False
    # Put on court (or paired) by the autopilot: "ถึงคิวคุณแล้ว".
    autopilot: bool = False


class CourtNow(BaseModel):
    """One court tonight: what's on it, for "คอร์ต 1 · 9′"."""

    court: str
    # None: standing free.
    started_at: datetime | None = None
    match_no: int | None = None
    mine: bool = False


class LineMatchState(BaseModel):
    # On court now, or just finished; None for neither.
    match: LineMatch | None = None
    # The pairing they're queued in, if any.
    next: LineMatch | None = None
    checked_in: bool = False
    # Checked in and not resting.
    ready: bool = False
    rest_since: datetime | None = None
    autopilot: bool = False
    courts: list[CourtNow] = []


class LineReadyIn(BaseModel):
    ready: bool


class LineMatchResultIn(BaseModel):
    outcome: Outcome
