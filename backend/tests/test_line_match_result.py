"""Members record their own match result in LINE: the first press counts at
once, ELO moves once whoever presses (a member or the admin), a member can
never change it afterwards, and "ผลไม่ถูก" only flags it for the admin."""

from datetime import UTC, datetime, timedelta

from fastapi.testclient import TestClient

from tests import test_niddeaw_pass as base
from tests.test_niddeaw_pass import SESSION_ID, MiniSupabase, admin, member, pid

# The LINE test world (eight members, one open night), shared with the Pass tests.
client = base.client
db = base.db

MM = "/api/admin/matchmaking"


def start(
    db: MiniSupabase,
    status: str = "in_progress",
    match_id: str = "11111111-1111-1111-1111-111111111111",
    players: tuple[str, ...] = ("Ball", "Bank", "Faa", "Ton"),
) -> str:
    now = datetime.now(UTC).isoformat()
    row = {
        "id": match_id,
        "session_id": SESSION_ID,
        "type": "double",
        "team1_player_ids": [pid(db, n) for n in players[: len(players) // 2]],
        "team2_player_ids": [pid(db, n) for n in players[len(players) // 2 :]],
        "status": status,
        "court": "2",
        "winner": None,
        "elo_delta_team1": None,
        "elo_delta_team2": None,
        "reported_by": None,
        "reported_at": None,
        "created_at": now,
        "updated_at": now,
    }
    db.tables["matches"].append(row)
    db.tables.setdefault("match_result_flags", [])
    return row["id"]


def elo(db: MiniSupabase, name: str) -> int:
    return next(p["elo_score"] for p in db.tables["players"] if p["nickname"] == name)


def test_the_card_shows_their_match_worded_from_their_side(
    client: TestClient, db: MiniSupabase
) -> None:
    start(db)
    card = client.get("/api/line/match", headers=member("Faa")).json()["match"]
    assert card["status"] == "in_progress"
    assert card["court"] == "2"
    assert [p["nickname"] for p in card["mates"]] == ["Faa", "Ton"]
    assert [p["nickname"] for p in card["opponents"]] == ["Ball", "Bank"]
    # Equal ratings: a win is worth what a loss costs, and it's worded from Faa's side.
    assert card["preview"]["win"]["mine"] > 0 > card["preview"]["win"]["theirs"]
    assert card["preview"]["lose"]["mine"] == -card["preview"]["win"]["mine"]
    # Someone not in the match has no card.
    assert client.get("/api/line/match", headers=member("Oum")).json()["match"] is None


def test_the_first_press_counts_and_moves_elo_once(client: TestClient, db: MiniSupabase) -> None:
    match_id = start(db)
    before = elo(db, "Ball")
    done = client.post(
        f"/api/line/match/{match_id}/result", json={"outcome": "win"}, headers=member("Ball")
    )
    assert done.status_code == 200, done.text
    card = done.json()["match"]
    assert card["outcome"] == "win" and card["reported_by_me"] and card["my_delta"] > 0
    assert card["my_elo"] == before + card["my_delta"]

    saved = db.tables["matches"][0]
    assert saved["status"] == "completed" and saved["winner"] == "team1"
    assert saved["reported_by"] == pid(db, "Ball") and saved["reported_at"]

    # The other side sees it from theirs, and who recorded it.
    theirs = client.get("/api/line/match", headers=member("Ton")).json()["match"]
    assert theirs["outcome"] == "lose" and theirs["reported_by_name"] == "Ball"
    assert not theirs["reported_by_me"]

    # A late press — another member's, or the admin's — changes nothing.
    after = elo(db, "Ball")
    late = client.post(
        f"/api/line/match/{match_id}/result", json={"outcome": "win"}, headers=member("Faa")
    )
    assert late.status_code == 409 and late.json()["detail"] == "มีคนบันทึกผลแมตช์นี้แล้ว"
    again = client.post(
        f"{MM}/matches/{match_id}/result", json={"winner": "team2"}, headers=admin()
    )
    assert again.status_code == 409
    assert elo(db, "Ball") == after
    assert db.tables["matches"][0]["winner"] == "team1"


def test_a_member_cannot_change_a_result_the_admin_recorded(
    client: TestClient, db: MiniSupabase
) -> None:
    match_id = start(db)
    assert (
        client.post(
            f"{MM}/matches/{match_id}/result", json={"winner": "draw"}, headers=admin()
        ).status_code
        == 200
    )
    assert db.tables["matches"][0]["reported_by"] is None
    took = client.post(
        f"/api/line/match/{match_id}/result", json={"outcome": "win"}, headers=member("Bank")
    )
    assert took.status_code == 409
    assert db.tables["matches"][0]["winner"] == "draw"


def test_only_players_in_a_started_match_can_press(client: TestClient, db: MiniSupabase) -> None:
    match_id = start(db, status="queued")
    queued = client.post(
        f"/api/line/match/{match_id}/result", json={"outcome": "lose"}, headers=member("Ball")
    )
    assert queued.status_code == 409
    db.tables["matches"][0]["status"] = "in_progress"
    outsider = client.post(
        f"/api/line/match/{match_id}/result", json={"outcome": "win"}, headers=member("Oum")
    )
    assert outsider.status_code == 403
    bad = client.post(
        f"/api/line/match/{match_id}/result", json={"outcome": "team1"}, headers=member("Ball")
    )
    assert bad.status_code == 422
    assert db.tables["matches"][0]["winner"] is None


def test_a_flag_tells_the_admin_and_changes_nothing(client: TestClient, db: MiniSupabase) -> None:
    match_id = start(db)
    client.post(
        f"/api/line/match/{match_id}/result", json={"outcome": "win"}, headers=member("Ball")
    )
    ratings = {n: elo(db, n) for n in ("Ball", "Bank", "Faa", "Ton")}
    for _ in range(2):  # pressing twice is one flag
        flagged = client.post(f"/api/line/match/{match_id}/flag", headers=member("Faa"))
        assert flagged.status_code == 200 and flagged.json()["match"]["flagged_by_me"]
    assert {n: elo(db, n) for n in ratings} == ratings
    assert db.tables["matches"][0]["winner"] == "team1"

    flags = client.get(
        f"{MM}/result-flags", params={"session_id": SESSION_ID}, headers=admin()
    ).json()
    assert [f["player_id"] for f in flags] == [pid(db, "Faa")]
    assert (
        client.get(
            f"{MM}/result-flags", params={"session_id": SESSION_ID}, headers=member("Faa")
        ).status_code
        == 401
    )

    # The admin corrects it: ELO reverses, the flag goes.
    fixed = client.patch(
        f"{MM}/matches/{match_id}/result", json={"winner": "team2"}, headers=admin()
    )
    assert fixed.status_code == 200
    assert elo(db, "Faa") > ratings["Faa"]
    assert (
        client.get(f"{MM}/result-flags", params={"session_id": SESSION_ID}, headers=admin()).json()
        == []
    )


def test_the_admin_can_dismiss_a_flag_and_keep_the_result(
    client: TestClient, db: MiniSupabase
) -> None:
    match_id = start(db)
    client.post(
        f"/api/line/match/{match_id}/result", json={"outcome": "draw"}, headers=member("Ton")
    )
    client.post(f"/api/line/match/{match_id}/flag", headers=member("Ball"))
    gone = client.delete(f"{MM}/matches/{match_id}/result-flags", headers=admin())
    assert gone.status_code == 204
    assert db.tables["match_result_flags"] == []
    assert db.tables["matches"][0]["winner"] == "draw"
    # Only a finished match can be flagged.
    other = start(db, match_id="22222222-2222-2222-2222-222222222222", players=("Oum", "Mew"))
    early = client.post(f"/api/line/match/{other}/flag", headers=member("Oum"))
    assert early.status_code == 409


def test_a_finished_match_leaves_the_card_after_a_while(
    client: TestClient, db: MiniSupabase
) -> None:
    match_id = start(db)
    client.post(
        f"/api/line/match/{match_id}/result", json={"outcome": "win"}, headers=member("Ball")
    )
    assert (
        client.get("/api/line/match", headers=member("Bank")).json()["match"]["status"]
        == "completed"
    )
    db.tables["matches"][0]["updated_at"] = (datetime.now(UTC) - timedelta(minutes=30)).isoformat()
    assert client.get("/api/line/match", headers=member("Bank")).json()["match"] is None
