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
    CourtNow,
    EloMove,
    LineMatch,
    LineMatchPlayer,
    LineMatchResultIn,
    LineMatchState,
    LineReadyIn,
    Outcome,
)
from app.models.match import Winner
from app.models.player import Player
from app.routers.line import _member
from app.services import autopilot, match_result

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
    if match_row["status"] == "in_progress":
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
        status=match_row["status"],
        # in_progress: when it went on court; otherwise when it was paired
        started_at=_when(
            match_row["updated_at" if match_row["status"] == "in_progress" else "created_at"]
        ),
        autopilot=bool(match_row.get("autopilot")),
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


def _state(supabase: Client, player: Player, *, nudge: bool = False) -> LineMatchState:
    """Everything the LINE home shows about their night on court: the match
    they're in (or just finished), the one they're queued for, whether
    they're resting, and what each court is doing."""
    nights = rows(supabase.table("sessions").select("*").eq("status", "open").execute())
    if not nights:
        return LineMatchState()
    ids = [str(n["id"]) for n in nights]
    checkin = next(
        iter(
            rows(
                supabase.table("checkins")
                .select("*")
                .in_("session_id", ids)
                .eq("player_id", str(player.id))
                .is_("checkout_time", "null")
                .execute()
            )
        ),
        None,
    )
    night = next(
        (n for n in nights if checkin and str(n["id"]) == str(checkin["session_id"])), None
    )
    if nudge and night and night.get("auto_courts"):
        autopilot.nudge(supabase, night["id"])

    active = rows(
        supabase.table("matches_numbered")
        .select("*")
        .in_("session_id", ids)
        .in_("status", ["in_progress", "queued"])
        .execute()
    )
    playing = [m for m in active if m["status"] == "in_progress" and _side(m, player.id)]
    current = (
        max(playing, key=lambda m: str(m["updated_at"]))
        if playing
        else _just_finished(supabase, player, ids)
    )
    queued = sorted(
        (m for m in active if m["status"] == "queued" and _side(m, player.id)),
        key=lambda m: (m.get("match_no") is None, m.get("match_no") or 0),
    )

    courts: list[CourtNow] = []
    if night:
        on_court = {
            str(m["court"]): m
            for m in active
            if m["status"] == "in_progress"
            and str(m["session_id"]) == str(night["id"])
            and m.get("court")
        }
        names = list(night.get("auto_courts") or []) or sorted(on_court, key=lambda c: (len(c), c))
        names += [c for c in sorted(on_court, key=lambda c: (len(c), c)) if c not in names]
        courts = [
            CourtNow(
                court=c,
                started_at=_when(on_court[c]["updated_at"]) if c in on_court else None,
                match_no=on_court[c].get("match_no") if c in on_court else None,
                mine=c in on_court and _side(on_court[c], player.id) is not None,
            )
            for c in names
        ]
    return LineMatchState(
        match=_card(supabase, current, player) if current else None,
        next=_card(supabase, queued[0], player) if queued else None,
        checked_in=checkin is not None,
        ready=checkin is not None and not checkin.get("paused_at"),
        rest_since=checkin.get("paused_at") if checkin else None,
        autopilot=bool(night and night.get("auto_courts")),
        courts=courts,
    )


def _just_finished(supabase: Client, player: Player, open_ids: list[str]) -> dict[str, Any] | None:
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
    return _state(supabase, _member(supabase, member), nudge=True)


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
    # The court is free: with the autopilot on, the next match goes on it.
    autopilot.run(supabase, found["session_id"])
    # Their answer is the match they just recorded, whatever comes next.
    state = _state(supabase, player)
    state.match = _card(supabase, _load(supabase, match_id, player), player)
    return state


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
    state = _state(supabase, player)
    state.match = _card(supabase, found, player)
    return state


@router.post("/ready", response_model=LineMatchState)
def set_ready(payload: LineReadyIn, supabase: SupabaseDep, member: LineMemberDep) -> LineMatchState:
    """ "พร้อมเล่น" off: resting — still checked in and billed as usual, but
    left out of pairings (the admin's suggestions and the autopilot) until
    they switch it back on. The same rest the admin can give them."""
    player = _member(supabase, member)
    ids = [
        str(n["id"])
        for n in rows(supabase.table("sessions").select("id").eq("status", "open").execute())
    ]
    changed = (
        rows(
            supabase.table("checkins")
            .update({"paused_at": None if payload.ready else datetime.now(UTC).isoformat()})
            .in_("session_id", ids)
            .eq("player_id", str(player.id))
            .is_("checkout_time", "null")
            .execute()
        )
        if ids
        else []
    )
    if not changed:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="เช็คอินก่อน แล้วค่อยกดพร้อมเล่น")
    if payload.ready:
        # back from a rest: a court may have stood empty for want of them
        autopilot.run(supabase, changed[0]["session_id"])
    return _state(supabase, player)
