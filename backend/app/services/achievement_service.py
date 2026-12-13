"""Achievement rows as the page draws them: with each member's face and name."""

from __future__ import annotations

from typing import Any

from supabase import Client

from app.db_utils import rows
from app.models.achievement import Achievement, AchievementPlayer

PHOTO_BUCKET = "achievements"
# The cabinet draws a photo at most ~560 CSS px wide (two columns on a
# laptop, one full-width card on a phone); 1200 covers that at 2x.
PHOTO_MAX_PX = 1200


def list_all(supabase: Client, player_id: str | None = None) -> list[Achievement]:
    """Every achievement, newest event first; on the same day, best place
    first. With `player_id`, only the ones that member was part of — for
    their profile."""
    query = supabase.table("achievements").select("*")
    if player_id:
        query = query.contains("player_ids", [player_id])
    result = query.order("event_date", desc=True).order("place").order("created_at").execute()
    found = rows(result)
    if player_id:
        found = [r for r in found if player_id in {str(pid) for pid in r.get("player_ids") or []}]
    return with_players(supabase, found)


def with_players(supabase: Client, achievement_rows: list[dict[str, Any]]) -> list[Achievement]:
    wanted = sorted({str(pid) for row in achievement_rows for pid in row.get("player_ids") or []})
    found: dict[str, AchievementPlayer] = {}
    if wanted:
        result = (
            supabase.table("players")
            .select("id, nickname, avatar_url, elo_level")
            .in_("id", wanted)
            .execute()
        )
        for player_row in rows(result):
            player = AchievementPlayer.model_validate(player_row)
            found[str(player.id)] = player
    out: list[Achievement] = []
    for row in achievement_rows:
        ids = [str(pid) for pid in row.get("player_ids") or []]
        out.append(
            Achievement.model_validate(
                {
                    **row,
                    "player_ids": ids,
                    "guest_names": row.get("guest_names") or [],
                    "players": [found[pid] for pid in ids if pid in found],
                }
            )
        )
    return out


def missing_players(supabase: Client, player_ids: list[str]) -> list[str]:
    """The ids in this list that are not a member of the club."""
    if not player_ids:
        return []
    result = supabase.table("players").select("id").in_("id", player_ids).execute()
    known = {str(row["id"]) for row in rows(result)}
    return [pid for pid in player_ids if pid not in known]
