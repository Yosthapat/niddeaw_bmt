"""Autopilot: with it on, a recorded result puts the next match on the freed
court by itself — the first queued match whose players are all free, else a
fresh pairing — and keeps a pairing queued ahead. Resting players are
skipped, and the admin's hand-made matches are never overridden."""

from collections.abc import Iterator
from datetime import UTC, datetime

import pytest
from fastapi.testclient import TestClient

from app.services import autopilot
from tests import test_niddeaw_pass as base
from tests.test_niddeaw_pass import NAMES, SESSION_ID, MiniSupabase, admin, member, pid

client = base.client
db = base.db

MM = "/api/admin/matchmaking"


@pytest.fixture(autouse=True)
def _fresh_nudge() -> Iterator[None]:
    autopilot.reset()
    yield
    autopilot.reset()


def check_in(db: MiniSupabase, *names: str, paused: bool = False) -> None:
    now = datetime.now(UTC).isoformat()
    for n in names:
        db.tables["checkins"].append(
            {
                "id": f"c-{n}",
                "session_id": SESSION_ID,
                "player_id": pid(db, n),
                "checkin_time": now,
                "checkout_time": None,
                "paused_at": now if paused else None,
            }
        )


def on(client: TestClient, courts: list[str], lookahead: int = 1) -> dict:
    r = client.put(
        f"{MM}/autopilot",
        json={"session_id": SESSION_ID, "courts": courts, "lookahead": lookahead},
        headers=admin(),
    )
    assert r.status_code == 200, r.text
    return r.json()


def live(db: MiniSupabase) -> list[dict]:
    return [m for m in db.tables["matches"] if m["status"] == "in_progress"]


def queued(db: MiniSupabase) -> list[dict]:
    return [m for m in db.tables["matches"] if m["status"] == "queued"]


def players(m: dict) -> set[str]:
    return {str(p) for p in (*m["team1_player_ids"], *m["team2_player_ids"])}


def test_turning_it_on_fills_the_courts_and_pairs_ahead(
    client: TestClient, db: MiniSupabase
) -> None:
    check_in(db, *NAMES)  # eight: two courts' worth, nobody left to pair ahead
    state = on(client, ["1", "2"])
    assert state["courts"] == ["1", "2"]
    on_court = live(db)
    assert sorted(m["court"] for m in on_court) == ["1", "2"]
    assert all(m["autopilot"] for m in on_court)
    assert not players(on_court[0]) & players(on_court[1])
    assert queued(db) == []
    # every match made counts for fairness, like a confirmed pairing
    assert {h["match_id"] for h in db.tables["pairing_history"]} == {m["id"] for m in on_court}


def test_a_result_puts_the_queued_pairing_on_the_freed_court(
    client: TestClient, db: MiniSupabase
) -> None:
    check_in(db, *NAMES)
    on(client, ["1"], lookahead=1)
    first = live(db)[0]
    nxt = queued(db)[0]
    assert not players(first) & players(nxt)
    # a member records it from LINE
    side = next(n for n in NAMES if pid(db, n) in {str(p) for p in first["team1_player_ids"]})
    done = client.post(
        f"/api/line/match/{first['id']}/result", json={"outcome": "win"}, headers=member(side)
    )
    assert done.status_code == 200, done.text
    now_on = live(db)
    assert [m["id"] for m in now_on] == [nxt["id"]] and now_on[0]["court"] == "1"
    # and the four who just finished are paired ahead again
    assert players(queued(db)[0]) == players(first)


def test_resting_players_are_skipped_and_their_pairing_waits(
    client: TestClient, db: MiniSupabase
) -> None:
    check_in(db, *NAMES)
    on(client, ["1"], lookahead=1)
    first, nxt = live(db)[0], queued(db)[0]
    resting = next(n for n in NAMES if pid(db, n) in players(nxt))
    r = client.post("/api/line/match/ready", json={"ready": False}, headers=member(resting))
    assert r.status_code == 200 and r.json()["ready"] is False
    client.post(f"{MM}/matches/{first['id']}/result", json={"winner": "draw"}, headers=admin())
    # their pairing can't go on; the four who just played are the only free
    # four left, so the court takes them instead
    now_on = live(db)
    assert len(now_on) == 1 and now_on[0]["id"] != nxt["id"]
    assert pid(db, resting) not in players(now_on[0])
    assert queued(db)[0]["id"] == nxt["id"]
    # back from the rest: nothing to free yet, it waits for the court
    back = client.post("/api/line/match/ready", json={"ready": True}, headers=member(resting))
    assert back.json()["ready"] is True and back.json()["next"]["match_id"] == nxt["id"]


def test_the_admins_hand_made_queue_goes_first(client: TestClient, db: MiniSupabase) -> None:
    check_in(db, *NAMES)
    mine = client.post(
        f"{MM}/confirm",
        json={
            "session_id": SESSION_ID,
            "type": "double",
            "team1_player_ids": [pid(db, "Ball"), pid(db, "Ton")],
            "team2_player_ids": [pid(db, "Oum"), pid(db, "Pee")],
            "status": "queued",
        },
        headers=admin(),
    ).json()
    on(client, ["3"], lookahead=0)
    started = live(db)
    assert [m["id"] for m in started] == [mine["id"]] and started[0]["court"] == "3"


def test_off_stops_new_matches_and_leaves_the_court_alone(
    client: TestClient, db: MiniSupabase
) -> None:
    check_in(db, *NAMES)
    on(client, ["1"], lookahead=0)
    running = live(db)[0]
    off = client.put(
        f"{MM}/autopilot", json={"session_id": SESSION_ID, "courts": None}, headers=admin()
    )
    assert off.status_code == 200 and off.json()["courts"] is None
    assert live(db)[0]["id"] == running["id"]
    client.post(f"{MM}/matches/{running['id']}/result", json={"winner": "team1"}, headers=admin())
    assert live(db) == []


def test_a_court_taken_out_gets_nothing_new(client: TestClient, db: MiniSupabase) -> None:
    check_in(db, *NAMES)
    on(client, ["1", "2"], lookahead=0)
    on_2 = next(m for m in live(db) if m["court"] == "2")
    on(client, ["1"], lookahead=0)
    assert any(m["id"] == on_2["id"] for m in live(db))  # still playing
    client.post(f"{MM}/matches/{on_2['id']}/result", json={"winner": "team2"}, headers=admin())
    assert [m["court"] for m in live(db)] == ["1"]


def test_too_few_players_leaves_the_court_free(client: TestClient, db: MiniSupabase) -> None:
    check_in(db, "Ball", "Bank", "Faa")
    on(client, ["1"])
    assert live(db) == [] and queued(db) == []


def test_settings_are_checked(client: TestClient, db: MiniSupabase) -> None:
    put = lambda body: client.put(
        f"{MM}/autopilot", json={"session_id": SESSION_ID, **body}, headers=admin()
    )
    assert put({"courts": ["1", "1"]}).status_code == 422
    assert put({"courts": []}).status_code == 422
    assert put({"courts": ["1"], "lookahead": 4}).status_code == 422
    assert (
        client.put(
            f"{MM}/autopilot",
            json={"session_id": SESSION_ID, "courts": ["1"]},
            headers=member("Ball"),
        ).status_code
        == 401
    )
    db.tables["sessions"][0]["status"] = "closed"
    assert put({"courts": ["1"]}).status_code in (400, 409)
    db.tables["sessions"][0]["status"] = "open"
    state = client.get(f"{MM}/autopilot", params={"session_id": SESSION_ID}, headers=admin()).json()
    assert state["courts"] is None and state["lookahead"] >= 1


def test_a_first_night_ticks_no_court(client: TestClient, db: MiniSupabase) -> None:
    """No court used tonight and no night before ran the autopilot: nothing is
    ticked, and the admin picks tonight's courts from the panel's 1-5."""
    db.tables["matches"] = [m for m in db.tables["matches"] if m["session_id"] != SESSION_ID]
    for s in db.tables["sessions"]:
        s["auto_courts"] = None
    state = client.get(f"{MM}/autopilot", params={"session_id": SESSION_ID}, headers=admin()).json()
    assert state["courts"] is None and state["suggested_courts"] == []

def test_the_line_card_shows_the_courts_and_the_next_match(
    client: TestClient, db: MiniSupabase
) -> None:
    check_in(db, *NAMES)
    on(client, ["1", "2"], lookahead=0)
    # a ninth player would wait; with eight, everyone is on court
    st = client.get("/api/line/match", headers=member("Ball")).json()
    assert st["autopilot"] and st["checked_in"] and st["ready"]
    assert [c["court"] for c in st["courts"]] == ["1", "2"] and all(
        c["started_at"] for c in st["courts"]
    )
    assert st["match"]["status"] == "in_progress" and st["match"]["autopilot"]
    assert sum(c["mine"] for c in st["courts"]) == 1
    # not checked in: no switch to rest with
    db.tables["checkins"] = [c for c in db.tables["checkins"] if c["player_id"] != pid(db, "Ball")]
    assert (
        client.post(
            "/api/line/match/ready", json={"ready": False}, headers=member("Ball")
        ).status_code
        == 409
    )


def test_an_autopilot_pairing_for_someone_who_left_is_let_go(
    client: TestClient, db: MiniSupabase
) -> None:
    check_in(db, *NAMES)
    on(client, ["1"], lookahead=1)
    first, nxt = live(db)[0], queued(db)[0]
    gone = next(iter(players(nxt)))
    for c in db.tables["checkins"]:
        if c["player_id"] == gone:
            c["checkout_time"] = datetime.now(UTC).isoformat()
    client.post(f"{MM}/matches/{first['id']}/result", json={"winner": "team1"}, headers=admin())
    assert all(m["id"] != nxt["id"] for m in db.tables["matches"])
    assert gone not in players(live(db)[0])
