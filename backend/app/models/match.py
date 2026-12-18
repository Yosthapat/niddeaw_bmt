from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel

from app.models.player import Player

MatchType = Literal["single", "double"]
MatchStatus = Literal["queued", "in_progress", "completed"]
Winner = Literal["team1", "team2", "draw"]

SetScore = tuple[int, int]

TEAM_SIZE_BY_TYPE: dict[MatchType, int] = {"single": 1, "double": 2}


class MatchResultSubmit(BaseModel):
    """Admin submits the outcome directly — win/loss/draw, no set scores."""

    winner: Winner


class Match(BaseModel):
    id: UUID
    session_id: UUID
    type: MatchType
    team1_player_ids: list[UUID]
    team2_player_ids: list[UUID]
    sets: list[SetScore] | None = None
    winner: Winner | None = None
    status: MatchStatus
    court: str | None = None
    elo_delta_team1: int | None = None
    elo_delta_team2: int | None = None
    # Each team's average ELO going into the match (elo_history.py): worked
    # back from today's ratings for a finished match, today's for one not
    # played yet. None where it can't be known.
    elo_team1: float | None = None
    elo_team2: float | None = None
    created_at: datetime
    updated_at: datetime
    # The club-wide running number, from the matches_numbered view. None on a
    # row that came straight back from an insert or update, which reads the
    # table and so has no rank to report; every list the UI numbers is read
    # through the view.
    match_no: int | None = None
    # The member who recorded the result in LINE, and when; None for a
    # result the admin recorded (db/migrations/0056).
    reported_by: UUID | None = None
    reported_at: datetime | None = None


class MatchResultFlag(BaseModel):
    """A player in the match told the admin its recorded result is wrong.
    Only a flag: the result and ELO stay until the admin corrects them."""

    match_id: UUID
    player_id: UUID
    created_at: datetime


class MatchCount(BaseModel):
    """How many matches the club has finished, all-time. Its own tiny
    endpoint rather than a field on a bigger payload because the home page
    polls it on its own and shouldn't drag a roster or a leaderboard along
    every few seconds."""

    completed: int


class PlayerMatchStat(BaseModel):
    """A player's overall record, shown side-by-side with their match opponents."""

    player: Player
    games: int
    wins: int
    draws: int
    losses: int
    score_percent: float
    elo_rank: int


class MatchDetail(BaseModel):
    """Head-to-head detail view for a single match."""

    match: Match
    team1: list[PlayerMatchStat]
    team2: list[PlayerMatchStat]
    duration_minutes: float | None = None
