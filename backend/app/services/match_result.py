"""Recording a match result — the one path the admin's บันทึกผล and a
member's press in LINE both go through, so a result moves ELO exactly once
whichever of them gets there first."""

import contextlib
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from typing import Any
from uuid import UUID

from fastapi import HTTPException, status
from supabase import Client

from app.db_utils import rows
from app.models.match import Winner
from app.services import elo_service, record_service

ALREADY_RECORDED = "แมตช์นี้บันทึกผลไปแล้ว"


def player_stats(supabase: Client, player_ids: list[UUID]) -> dict[UUID, elo_service.PlayerStatRow]:
    result = (
        supabase.table("players")
        .select("id, elo_score, games, wins, draws, losses")
        .in_("id", [str(pid) for pid in player_ids])
        .execute()
    )
    return {
        UUID(row["id"]): {
            "elo_score": row["elo_score"],
            "games": row["games"],
            "wins": row["wins"],
            "draws": row["draws"],
            "losses": row["losses"],
        }
        for row in rows(result)
    }


def write_player_stats(supabase: Client, stats: dict[UUID, elo_service.PlayerStatRow]) -> None:
    """One update per player, each to a different row — fully independent, so
    run them concurrently instead of paying for N sequential Supabase
    round-trips on every match result (up to 4 for a doubles match)."""
    if not stats:
        return

    def write(pid: UUID, row: elo_service.PlayerStatRow) -> None:
        supabase.table("players").update(
            {
                "elo_score": row["elo_score"],
                "elo_level": elo_service.get_tier(row["elo_score"]),
                "games": row["games"],
                "wins": row["wins"],
                "draws": row["draws"],
                "losses": row["losses"],
            }
        ).eq("id", str(pid)).execute()

    with ThreadPoolExecutor(max_workers=len(stats)) as pool:
        futures = [pool.submit(write, pid, row) for pid, row in stats.items()]
        for future in futures:
            future.result()


def team_ids(match_row: dict[str, Any]) -> tuple[list[UUID], list[UUID]]:
    return (
        [UUID(pid) for pid in match_row["team1_player_ids"]],
        [UUID(pid) for pid in match_row["team2_player_ids"]],
    )


def preview(supabase: Client, match_row: dict[str, Any]) -> dict[Winner, tuple[int, int]]:
    """What each outcome would move the two teams by, from today's ratings.
    apply_match_result is pure, so this writes nothing."""
    team1, team2 = team_ids(match_row)
    stats = player_stats(supabase, team1 + team2)
    out: dict[Winner, tuple[int, int]] = {}
    winners: tuple[Winner, ...] = ("team1", "draw", "team2")
    for winner in winners:
        _, d1, d2 = elo_service.apply_match_result(stats, team1, team2, winner)
        out[winner] = (d1, d2)
    return out


def record(
    supabase: Client, match_row: dict[str, Any], winner: Winner, reported_by: UUID | None = None
) -> dict[str, Any]:
    """Records the result and moves everyone's ELO, once.

    Claim the match before touching anybody's record, and let the database
    decide who claimed it: the update only matches a row that is not
    completed yet, so of two requests — the admin's and a member's, or two
    members on the same court — exactly one gets a row back. The other is
    told it was already recorded (409) and nothing of theirs is applied.

    The order is the point. Writing the stats first and the status second
    left a gap: a dropped connection between them and the players kept the
    night's games while the match stayed in_progress, so the next press
    counted the same four players twice. Claiming first cannot do that — if
    the stats write then fails, the match is completed with nobody counted,
    an under-count the stats audit lists and repairs.

    reported_by is the member who pressed it in LINE, None for the admin.
    It is only written when set, so the admin path keeps working on a
    database that has not had 0056 yet.
    """
    if match_row["status"] == "completed":
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=ALREADY_RECORDED)
    now = datetime.now(UTC).isoformat()
    claim: dict[str, Any] = {"winner": winner, "status": "completed", "updated_at": now}
    if reported_by is not None:
        claim["reported_by"] = str(reported_by)
        claim["reported_at"] = now
    claimed = (
        supabase.table("matches")
        .update(claim)
        .eq("id", str(match_row["id"]))
        .neq("status", "completed")
        .execute()
    )
    if not rows(claimed):
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=ALREADY_RECORDED)
    record_service.invalidate()

    team1, team2 = team_ids(match_row)
    updated_stats, delta_team1, delta_team2 = elo_service.apply_match_result(
        player_stats(supabase, team1 + team2), team1, team2, winner
    )
    write_player_stats(supabase, updated_stats)
    # The deltas are what a correction later reverses by, so they are stored
    # once the move they describe has actually been made.
    stored = (
        supabase.table("matches")
        .update({"elo_delta_team1": delta_team1, "elo_delta_team2": delta_team2})
        .eq("id", str(match_row["id"]))
        .execute()
    )
    return rows(stored)[0]


def clear_flags(supabase: Client, match_id: UUID | str) -> None:
    """Drops the "ผลไม่ถูก" flags on a match once the admin has dealt with
    it. Best-effort: on a database without 0056 there is no table, and
    that must not stop the correction itself."""
    with contextlib.suppress(Exception):
        supabase.table("match_result_flags").delete().eq("match_id", str(match_id)).execute()
