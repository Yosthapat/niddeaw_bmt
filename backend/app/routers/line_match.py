"""A member records their own match result in LINE.

Whoever in the match presses first counts, at once — no second player has
to confirm, because the admin can correct a wrong result afterwards (แก้ผล
reverses the ELO it moved). A member cannot change a result once it is in;
they can only flag it for the admin ("ผลไม่ถูก? แจ้งแอดมิน").

The press goes through match_result.record, the same claim the admin's
บันทึกผล uses, so a member and the admin pressing together still move ELO
once: the second is told it was already recorded.
"""

from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID

from fastapi import APIRouter, HTTPException, status
from supabase import Client

from app.db_utils import rows
from app.deps import LineMemberDep, SupabaseDep
from app.models.line_match import (
    EloMove,
    LineMatch,
    LineMatchPlayer,
    LineMatchResultIn,
    LineMatchState,
    Outcome,
)
from app.models.match import Winner
from app.models.player import Player
from app.routers.line import _member
from app.services import match_result

router = APIRouter(prefix="/api/line/match", tags=["line-match"])

# A finished match stays on their LINE home this long — enough to see the
# result and its ELO, and to flag it if it's wrong — then the card goes.
DONE_WINDOW = timedelta(minutes=20)
# Completed matches looked through for theirs: a night has a few courts, so
# the last handful always covers the past twenty minutes.
RECENT_COMPLETED = 12

NOT_IN_MATCH = "คุณไม่ได้อยู่ในแมตช์นี้"
NOT_STARTED = "แมตช์นี้ยังไม่เริ่ม รอแอดมินกดเริ่มแข่งก่อน"
TAKEN = "มีคนบันทึกผลแมตช์นี้แล้ว"


def _side(match_row: dict[str, Any], player_id: UUID) -> str | None:
    pid = str(player_id)
    if pid in {str(p) for p in match_row["team1_player_ids"]}:
        return "team1"
    if pid in {str(p) for p in match_row["team2_player_ids"]}:
        return "team2"
    return None


def _winner_for(side: str, outcome: Outcome) -> Winner:
    if outcome == "draw":
        return "draw"
    other = "team2" if side == "team1" else "team1"
    return side if outcome == "win" else other  # type: ignore[return-value]


def _outcome_for(side: str, winner: str | None) -> Outcome | None:
    if winner is None:
        return None
    if winner == "draw":
        return "draw"
    return "win" if winner == side else "lose"


def _when(value: Any) -> datetime:
    when = value if isinstance(value, datetime) else datetime.fromisoformat(str(value))
    return when if when.tzinfo else when.replace(tzinfo=UTC)


def _flagged(supabase: Client, match_id: str, player_id: UUID) -> bool:
    try:
        return bool(
            rows(
                supabase.table("match_result_flags")
                .select("match_id")
                .eq("match_id", match_id)
                .eq("player_id", str(player_id))
                .limit(1)
                .execute()
            )
        )
    except Exception:  # noqa: BLE001 - no table before 0056: nobody has flagged
        return False


def _card(supabase: Client, match_row: dict[str, Any], player: Player) -> LineMatch:
    side = _side(match_row, player.id)
    assert side is not None
    other = "team2" if side == "team1" else "team1"
    mine_ids = [str(p) for p in match_row[f"{side}_player_ids"]]
    mine_ids.sort(key=lambda p: p != str(player.id))
    their_ids = [str(p) for p in match_row[f"{other}_player_ids"]]
    reporter = match_row.get("reported_by")
    wanted = {*mine_ids, *their_ids, *([str(reporter)] if reporter else [])}
    people = {
        str(p["id"]): p
        for p in rows(
            supabase.table("players")
            .select("id, nickname, avatar_url, elo_score")
            .in_("id", list(wanted))
            .execute()
        )
    }

    def who(pid: str) -> LineMatchPlayer:
        p = people.get(pid, {})
        return LineMatchPlayer(
            id=UUID(pid), nickname=p.get("nickname", "?"), avatar_url=p.get("avatar_url")
        )

    completed = match_row["status"] == "completed"
    preview: dict[Outcome, EloMove] | None = None
    if not completed:
        moves = match_result.preview(supabase, match_row)
        preview = {}
        outcomes: tuple[Outcome, ...] = ("win", "draw", "lose")
        for outcome in outcomes:
            d1, d2 = moves[_winner_for(side, outcome)]
            mine, theirs = (d1, d2) if side == "team1" else (d2, d1)
            preview[outcome] = EloMove(mine=mine, theirs=theirs)
    delta = match_row.get(f"elo_delta_{side}") if completed else None
    my_elo = people.get(str(player.id), {}).get("elo_score", player.elo_score)
    return LineMatch(
        match_id=match_row["id"],
        match_no=match_row.get("match_no"),
        court=match_row.get("court"),
        status="completed" if completed else "in_progress",
        started_at=_when(match_row["updated_at"] if not completed else match_row["created_at"]),
        mates=[who(p) for p in mine_ids],
        opponents=[who(p) for p in their_ids],
        preview=preview,
        outcome=_outcome_for(side, match_row.get("winner")) if completed else None,
        my_delta=delta,
        my_elo=my_elo,
        reported_by_name=people[str(reporter)]["nickname"]
        if reporter and str(reporter) in people
        else None,
        reported_by_me=bool(reporter) and str(reporter) == str(player.id),
        reported_at=match_row.get("reported_at"),
        flagged_by_me=completed and _flagged(supabase, str(match_row["id"]), player.id),
    )


def _current(supabase: Client, player: Player) -> dict[str, Any] | None:
    """Their match on court now, else the one they just finished."""
    open_ids = [
        str(s["id"])
        for s in rows(supabase.table("sessions").select("id").eq("status", "open").execute())
    ]
    if not open_ids:
        return None
    playing = [
        m
        for m in rows(
            supabase.table("matches_numbered")
            .select("*")
            .in_("session_id", open_ids)
            .eq("status", "in_progress")
            .execute()
        )
        if _side(m, player.id)
    ]
    if playing:
        return max(playing, key=lambda m: str(m["updated_at"]))
    since = datetime.now(UTC) - DONE_WINDOW
    for m in rows(
        supabase.table("matches_numbered")
        .select("*")
        .in_("session_id", open_ids)
        .eq("status", "completed")
        .order("updated_at", desc=True)
        .limit(RECENT_COMPLETED)
        .execute()
    ):
        if _side(m, player.id) and _when(m["updated_at"]) >= since:
            return m
    return None


def _load(supabase: Client, match_id: UUID, player: Player) -> dict[str, Any]:
    found = rows(
        supabase.table("matches_numbered").select("*").eq("id", str(match_id)).limit(1).execute()
    )
    if not found:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="ไม่พบแมตช์นี้")
    if _side(found[0], player.id) is None:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=NOT_IN_MATCH)
    return found[0]


@router.get("", response_model=LineMatchState)
def my_match(supabase: SupabaseDep, member: LineMemberDep) -> LineMatchState:
    player = _member(supabase, member)
    found = _current(supabase, player)
    return LineMatchState(match=_card(supabase, found, player) if found else None)


@router.post("/{match_id}/result", response_model=LineMatchState)
def record_result(
    match_id: UUID, payload: LineMatchResultIn, supabase: SupabaseDep, member: LineMemberDep
) -> LineMatchState:
    player = _member(supabase, member)
    found = _load(supabase, match_id, player)
    if found["status"] == "queued":
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=NOT_STARTED)
    side = _side(found, player.id)
    assert side is not None
    try:
        match_result.record(
            supabase, found, _winner_for(side, payload.outcome), reported_by=player.id
        )
    except HTTPException as exc:
        if exc.status_code == status.HTTP_409_CONFLICT:
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=TAKEN) from exc
        raise
    return LineMatchState(match=_card(supabase, _load(supabase, match_id, player), player))


@router.post("/{match_id}/flag", response_model=LineMatchState)
def flag_result(match_id: UUID, supabase: SupabaseDep, member: LineMemberDep) -> LineMatchState:
    """ "ผลไม่ถูก": tells the admin, changes nothing. Pressing it again is a
    no-op — one flag per player per match."""
    player = _member(supabase, member)
    found = _load(supabase, match_id, player)
    if found["status"] != "completed":
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="แมตช์นี้ยังไม่มีผล")
    supabase.table("match_result_flags").upsert(
        {"match_id": str(match_id), "player_id": str(player.id)}, on_conflict="match_id,player_id"
    ).execute()
    return LineMatchState(match=_card(supabase, found, player))
