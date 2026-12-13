"""Tournaments club members played outside the club, and the place they
took — the Hall of Fame's trophy cabinet."""

from datetime import date, datetime
from typing import Annotated
from uuid import UUID

from pydantic import BaseModel, Field, StringConstraints, model_validator

from app.models.fields import EditForm, Name
from app.models.player import EloTier

MAX_PEOPLE = 4
"""A doubles pair, or a small team event. Matches the table's check."""

Level = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=40)]
"""The level (มือ) the event was played at, as the event called it: BGO, N, S…"""

Place = Annotated[int, Field(ge=1, le=16)]


class AchievementCreate(BaseModel):
    event_name: Name
    event_date: date
    level: Level | None = None
    place: Place
    player_ids: list[UUID] = Field(default_factory=list, max_length=MAX_PEOPLE)
    guest_names: list[Name] = Field(default_factory=list, max_length=MAX_PEOPLE)

    @model_validator(mode="after")
    def _someone_went(self) -> "AchievementCreate":
        people = len(self.player_ids) + len(self.guest_names)
        if not 1 <= people <= MAX_PEOPLE:
            raise ValueError(f"needs 1 to {MAX_PEOPLE} people")
        if len(set(self.player_ids)) != len(self.player_ids):
            raise ValueError("the same member twice")
        return self


class AchievementUpdate(EditForm):
    NOT_NULL = frozenset({"event_name", "event_date", "place", "player_ids", "guest_names"})

    event_name: Name | None = None
    event_date: date | None = None
    level: Level | None = None
    place: Place | None = None
    player_ids: list[UUID] | None = Field(default=None, max_length=MAX_PEOPLE)
    guest_names: list[Name] | None = Field(default=None, max_length=MAX_PEOPLE)


class AchievementPlayer(BaseModel):
    """A member on the card: enough for a face, a name and a link."""

    id: UUID
    nickname: str
    avatar_url: str | None = None
    elo_level: EloTier


class Achievement(BaseModel):
    id: UUID
    event_name: str
    event_date: date
    level: str | None = None
    place: int
    player_ids: list[UUID]
    players: list[AchievementPlayer]
    """The members in player_ids, in that order. A member deleted since is
    left out here; their id stays in player_ids."""
    guest_names: list[str]
    photo_url: str | None = None
    created_at: datetime
