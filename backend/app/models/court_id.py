"""NIDDEAW ID: a Pass holder's player card (services/court_id.py)."""

from datetime import datetime
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, Field, StringConstraints

Hand = Literal["right", "left"]
GearSlot = Literal["racket", "shoe", "string", "grip"]
SLOTS: tuple[GearSlot, ...] = ("racket", "shoe", "string", "grip")

Rating = Annotated[int, Field(ge=0, le=10)]
Text = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]


class Ratings(BaseModel):
    """Their own 0–10 view of six parts of their game."""

    power: Rating = 5
    defense: Rating = 5
    speed: Rating = 5
    control: Rating = 5
    footwork: Rating = 5
    tactics: Rating = 5


class GearIn(BaseModel):
    brand: Annotated[Text, StringConstraints(max_length=20)] | None = None
    model: Annotated[Text, StringConstraints(max_length=60)]
    custom: bool = False
    """Typed by the member, not picked from the catalogue; only these may
    carry the member's own picture."""
    tension: Annotated[int, Field(ge=10, le=40)] | None = None
    """lbs — strings only."""


class Gear(GearIn):
    photo_url: str | None = None
    """The member's own picture of a custom item; set by the upload."""


class CourtIdIn(BaseModel):
    hand: Hand | None = None
    height_cm: Annotated[int, Field(ge=100, le=230)] | None = None
    handle: Annotated[Text, StringConstraints(max_length=30)] | None = None
    ratings: Ratings = Ratings()
    gear: dict[GearSlot, GearIn] = {}


class CourtId(BaseModel):
    hand: Hand | None = None
    height_cm: int | None = None
    handle: str | None = None
    ratings: Ratings = Ratings()
    gear: dict[GearSlot, Gear] = {}
    updated_at: datetime | None = None


class PublicCourtId(CourtId):
    """On their profile. `active` is false once the pass has run out: the
    card still shows, greyed."""

    active: bool
    best_streak: int


class MyCourtId(BaseModel):
    """Their own card in LINE: None until first saved. `editable` while
    the pass runs."""

    player_id: UUID
    card: CourtId | None
    editable: bool
    best_streak: int
