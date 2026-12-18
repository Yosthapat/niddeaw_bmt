"""Autopilot: the night runs its own courts while the admin plays.

The admin turns it on for a night and picks the courts in use
(sessions.auto_courts, db/migrations/0057). From then on, whenever a court
is free — no in_progress match on it — the autopilot puts the next match
on it:

1. the first queued match (queue order) whose players are all free: still
   checked in, not resting ("พัก"), not on another court;
2. or, with nothing in the queue ready, a fresh pairing from the players
   waiting, made by the same suggester the admin's screen uses (fairness,
   ELO balance, locked pairs, Pass perks).

Then it keeps auto_lookahead pairings queued ahead, so the players in them
see in LINE that they're next.

A court only frees when a result is recorded, so run() is called right
after every result (a member's press in LINE or the admin's) and after the
other events that can open a court or a player: the settings changing, a
member coming back from a rest, the admin cancelling a match. nudge() is
the safety net for whatever no event reaches (a member checking in, say):
the screens that poll call it, at most once every NUDGE_EVERY seconds.

The admin stays in charge. Everything they do by hand works as before;
the autopilot only fills courts that stand empty, and never touches a
match on court. Turning it off (or closing the night) stops it at once.

One run at a time per night, under a lock: two results recorded together
would otherwise both see the same free court, or the same next match, and
put it on twice. The lock is in this process, which is enough because the
backend runs as one (deploy/render.yaml: a single uvicorn). If that ever
changes, the queued→in_progress claim below still can't start one match
twice, but two fresh pairings could share a court.
"""

import logging
import threading
import time
from datetime import UTC, datetime
from typing import Any
from uuid import UUID

from supabase import Client

from app.db_utils import rows
from app.services import queue_service

log = logging.getLogger(__name__)

NUDGE_EVERY = 20.0  # seconds between safety-net runs per night
LOCK_WAIT = 10.0  # a run takes well under a second; never hang a request on one
MAX_LOOKAHEAD = 3

_guard = threading.Lock()
_locks: dict[str, threading.Lock] = {}
_last_nudge: dict[str, float] = {}


def reset() -> None:
    """Forget the nudge clock (tests)."""
    with _guard:
        _last_nudge.clear()


def _lock_for(session_id: str) -> threading.Lock:
    with _guard:
        return _locks.setdefault(session_id, threading.Lock())


def run(supabase: Client, session_id: UUID | str) -> list[dict[str, Any]]:
    """Fills tonight's free courts, if the autopilot is on. Returns the
    matches it put on court. Never raises: whatever called it (a result
    being recorded, most often) has already done its own job."""
    sid = str(session_id)
    lock = _lock_for(sid)
    if not lock.acquire(timeout=LOCK_WAIT):
        return []
    try:
        return _tick(supabase, sid)
    except Exception:
        log.exception("autopilot run failed for session %s", sid)
        return []
    finally:
        lock.release()


def nudge(supabase: Client, session_id: UUID | str) -> None:
    """run(), at most once every NUDGE_EVERY seconds per night — for the
    endpoints that are polled, so a court nobody's event reached still
    fills within moments."""
    sid = str(session_id)
    now = time.monotonic()
    with _guard:
        if now - _last_nudge.get(sid, -NUDGE_EVERY) < NUDGE_EVERY:
            return
        _last_nudge[sid] = now
    run(supabase, sid)


def settings(session: dict[str, Any]) -> tuple[list[str] | None, int]:
    courts = session.get("auto_courts")
    return (list(courts) if courts else None), int(session.get("auto_lookahead") or 0)


def _players(match: dict[str, Any]) -> set[str]:
    return {str(p) for p in (*match["team1_player_ids"], *match["team2_player_ids"])}


def _committed(busy: set[str], queued: list[dict[str, Any]]) -> set[str]:
    """Everyone on court or already in a queued pairing: not free to pair."""
    out = set(busy)
    for m in queued:
        out |= _players(m)
    return out


def _fresh_pairing(
    supabase: Client, sid: str, committed: set[str]
) -> tuple[list[UUID], list[UUID]] | None:
    suggestions, _ = queue_service.build_suggestions(
        supabase, UUID(sid), committed_ids={UUID(p) for p in committed}
    )
    if not suggestions:
        return None
    first = suggestions[0]
    return list(first.team1_player_ids), list(first.team2_player_ids)


def _tick(supabase: Client, sid: str) -> list[dict[str, Any]]:
    found = rows(supabase.table("sessions").select("*").eq("id", sid).limit(1).execute())
    if not found or found[0].get("status") != "open":
        return []
    courts, lookahead = settings(found[0])
    if not courts:
        return []

    matches = rows(
        supabase.table("matches")
        .select("*")
        .eq("session_id", sid)
        .in_("status", ["in_progress", "queued"])
        .execute()
    )
    live = [m for m in matches if m["status"] == "in_progress"]
    queued = sorted(
        (m for m in matches if m["status"] == "queued"),
        key=lambda m: (str(m["created_at"]), str(m["id"])),
    )
    checkins = queue_service._fetch_checkins(supabase, UUID(sid))
    here = {str(c["player_id"]) for c in checkins}
    ready = {str(c["player_id"]) for c in checkins if not c.get("paused_at")}

    # A pairing the autopilot made for someone who has since gone home can
    # never be played: let it go, so its other three get paired again.
    # One the admin made stays for the admin to sort out.
    for m in list(queued):
        if m.get("autopilot") and not _players(m) <= here:
            supabase.table("matches").delete().eq("id", str(m["id"])).eq(
                "status", "queued"
            ).execute()
            queued.remove(m)

    busy: set[str] = set()
    for m in live:
        busy |= _players(m)
    taken = {str(m["court"]) for m in live if m.get("court")}
    started: list[dict[str, Any]] = []
    now = datetime.now(UTC).isoformat()

    for court in courts:
        if court in taken:
            continue
        pick = next((m for m in queued if _players(m) <= ready and not _players(m) & busy), None)
        if pick is not None:
            claimed = rows(
                supabase.table("matches")
                .update(
                    {"status": "in_progress", "court": court, "autopilot": True, "updated_at": now}
                )
                .eq("id", str(pick["id"]))
                .eq("status", "queued")
                .execute()
            )
            queued.remove(pick)
            if not claimed:  # the admin moved it in the meantime
                continue
            started.append(claimed[0])
        else:
            fresh = _fresh_pairing(supabase, sid, _committed(busy, queued))
            if fresh is None:
                break  # not four free players: the other courts can't fill either
            started.append(
                queue_service.insert_match(
                    supabase,
                    UUID(sid),
                    fresh[0],
                    fresh[1],
                    status="in_progress",
                    court=court,
                    autopilot=True,
                )
            )
        busy |= _players(started[-1])
        taken.add(court)

    # Pair ahead, so the next four know they're up before a court frees.
    while len(queued) < min(lookahead, MAX_LOOKAHEAD):
        fresh = _fresh_pairing(supabase, sid, _committed(busy, queued))
        if fresh is None:
            break
        queued.append(
            queue_service.insert_match(
                supabase, UUID(sid), fresh[0], fresh[1], status="queued", court=None, autopilot=True
            )
        )
    if started:
        log.info("autopilot started %d match(es) in session %s", len(started), sid)
    return started
