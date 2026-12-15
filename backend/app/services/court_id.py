"""NIDDEAW ID: a Pass holder's player card.

A holder writes how they play and what they play with; the card shows it
beside numbers the club works out. Only a running pass may write it. Once
the pass ends the card stays, read-only, and the profile greys it.

Gear is either picked from the catalogue the site ships (with its own
product picture) or typed by the member, who may then add their own
photo of it. Those photos go in the avatars bucket, shrunk like an avatar,
and are removed when replaced or no longer used.
"""

from __future__ import annotations

import contextlib
from datetime import UTC, datetime
from typing import Any
from uuid import UUID

from supabase import Client

from app.db_utils import rows
from app.models.court_id import SLOTS, CourtId, CourtIdIn, Gear, GearSlot
from app.services.image_service import avatar_jpeg, avatar_path, storage_path_from_url

TABLE = "player_court_ids"
PHOTO_BUCKET = "avatars"
PHOTO_CACHE_SECONDS = "31536000"
MAX_PHOTO_BYTES = 2 * 1024 * 1024


def get(supabase: Client, player_id: UUID | str) -> CourtId | None:
    found = rows(
        supabase.table(TABLE).select("*").eq("player_id", str(player_id)).limit(1).execute()
    )
    return CourtId.model_validate(found[0]) if found else None


def save(supabase: Client, player_id: UUID | str, data: CourtIdIn) -> CourtId:
    """Write the card. A custom item keeps its photo while it stays the
    same item; anything else drops the photo (and the file)."""
    pid = str(player_id)
    before = get(supabase, pid)
    old = before.gear if before else {}
    gear: dict[str, dict[str, Any]] = {}
    for slot, item in data.gear.items():
        kept = old.get(slot)
        photo = (
            kept.photo_url
            if kept and item.custom and kept.custom and _same(kept, item.brand, item.model)
            else None
        )
        entry = Gear(**item.model_dump(), photo_url=photo)
        if slot != "string":
            entry.tension = None
        gear[slot] = entry.model_dump()
    for slot, kept in old.items():
        if kept.photo_url and gear.get(slot, {}).get("photo_url") != kept.photo_url:
            _remove(supabase, kept.photo_url)
    supabase.table(TABLE).upsert(
        {
            "player_id": pid,
            "hand": data.hand,
            "height_cm": data.height_cm,
            "handle": data.handle,
            "ratings": data.ratings.model_dump(),
            "gear": gear,
            "updated_at": datetime.now(UTC).isoformat(),
        },
        on_conflict="player_id",
    ).execute()
    saved = get(supabase, pid)
    assert saved is not None
    return saved


def set_photo(supabase: Client, player_id: UUID | str, slot: GearSlot, data: bytes) -> CourtId:
    """Their own picture of a custom item already on the card.

    Raises LookupError when that slot holds no custom item, ValueError for
    bytes that are not an image."""
    pid = str(player_id)
    card = get(supabase, pid)
    item = card.gear.get(slot) if card else None
    if card is None or item is None or not item.custom:
        raise LookupError(slot)
    jpeg = avatar_jpeg(data)
    path = avatar_path(f"gear-{pid[:8]}-{slot}", jpeg)
    bucket = supabase.storage.from_(PHOTO_BUCKET)
    bucket.upload(
        path,
        jpeg,
        {"content-type": "image/jpeg", "cache-control": PHOTO_CACHE_SECONDS, "upsert": "true"},
    )
    url = str(bucket.get_public_url(path))
    if item.photo_url and item.photo_url != url:
        _remove(supabase, item.photo_url)
    gear = {s: g.model_dump() for s, g in card.gear.items()}
    gear[slot]["photo_url"] = url
    supabase.table(TABLE).update({"gear": gear}).eq("player_id", pid).execute()
    saved = get(supabase, pid)
    assert saved is not None
    return saved


def clear_photo(supabase: Client, player_id: UUID | str, slot: GearSlot) -> CourtId | None:
    pid = str(player_id)
    card = get(supabase, pid)
    item = card.gear.get(slot) if card else None
    if card is None or item is None or not item.photo_url:
        return card
    _remove(supabase, item.photo_url)
    gear = {s: g.model_dump() for s, g in card.gear.items()}
    gear[slot]["photo_url"] = None
    supabase.table(TABLE).update({"gear": gear}).eq("player_id", pid).execute()
    return get(supabase, pid)


def best_win_streak(supabase: Client, player_id: UUID | str) -> int:
    """Most wins in a row across their finished matches — read from their
    own matches only, so a profile visit stays cheap."""
    pid = str(player_id)
    columns = "id,winner,team1_player_ids,team2_player_ids,created_at,updated_at,status"
    found: dict[str, dict[str, Any]] = {}
    for side in ("team1_player_ids", "team2_player_ids"):
        for m in rows(supabase.table("matches").select(columns).contains(side, [pid]).execute()):
            if m.get("status") == "completed":
                found[str(m["id"])] = m
    best = run = 0
    for m in sorted(
        found.values(), key=lambda m: str(m.get("updated_at") or m.get("created_at") or "")
    ):
        side = "team1" if pid in [str(x) for x in m.get("team1_player_ids") or []] else "team2"
        run = run + 1 if m.get("winner") == side else 0
        best = max(best, run)
    return best


def _same(item: Gear, brand: str | None, model: str) -> bool:
    return (item.brand or "").casefold() == (
        brand or ""
    ).casefold() and item.model.casefold() == model.casefold()


def _remove(supabase: Client, url: str) -> None:
    """Best effort: a photo nobody will see any more."""
    path = storage_path_from_url(url, PHOTO_BUCKET)
    if not path:
        return
    with contextlib.suppress(Exception):
        supabase.storage.from_(PHOTO_BUCKET).remove([path])


__all__ = ["SLOTS", "best_win_streak", "clear_photo", "get", "save", "set_photo"]
