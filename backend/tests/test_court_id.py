# ruff: noqa: F811 — db and client are the shared fixtures from test_niddeaw_pass
"""NIDDEAW ID: a Pass holder's player card — written in LINE while the pass
runs, shown on their profile, greyed once it ends."""

import io
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import uuid4

from fastapi.testclient import TestClient
from PIL import Image

from tests.test_niddeaw_pass import (  # noqa: F401 — client, db: fixtures
    SESSION_ID,
    MiniSupabase,
    client,
    db,
    member,
    pid,
)


def give_pass(db: MiniSupabase, name: str, ends_in_days: float = 20) -> None:
    now = datetime.now(UTC)
    db.tables.setdefault("passes", []).append(
        {"id": str(uuid4()), "player_id": pid(db, name), "credits": 249,
         "starts_at": (now - timedelta(days=30 - ends_in_days)).isoformat(),
         "ends_at": (now + timedelta(days=ends_in_days)).isoformat()}
    )  # fmt: skip


def png() -> bytes:
    out = io.BytesIO()
    Image.new("RGB", (40, 20), (200, 30, 120)).save(out, format="PNG")
    return out.getvalue()


CARD: dict[str, Any] = {
    "hand": "right",
    "height_cm": 176,
    "handle": "@ball.bmt",
    "ratings": {"power": 8, "defense": 5, "speed": 7, "control": 6, "footwork": 6, "tactics": 5},
    "gear": {
        "racket": {"brand": "YONEX", "model": "ASTROX 88D PRO"},
        "string": {"brand": "YONEX", "model": "BG80", "tension": 26},
        "grip": {"brand": "YONEX", "model": "AC102EX SUPER GRAP", "tension": 30},
    },
}


def test_only_a_running_pass_writes_the_card(client: TestClient, db: MiniSupabase) -> None:
    db.tables["player_court_ids"] = []
    mine = client.get("/api/line/pass/court-id", headers=member("Ball")).json()
    assert mine == {
        "player_id": pid(db, "Ball"),
        "card": None,
        "editable": False,
        "best_streak": 0,
    }
    assert (
        client.put("/api/line/pass/court-id", json=CARD, headers=member("Ball")).status_code == 403
    )

    give_pass(db, "Ball")
    saved = client.put("/api/line/pass/court-id", json=CARD, headers=member("Ball")).json()
    assert saved["editable"] is True
    card = saved["card"]
    assert card["ratings"]["power"] == 8 and card["hand"] == "right"
    assert card["gear"]["string"]["tension"] == 26
    # a tension only means something on a string
    assert card["gear"]["grip"]["tension"] is None
    assert card["gear"]["racket"]["custom"] is False


def test_the_profile_shows_it_and_greys_it_once_the_pass_ends(
    client: TestClient, db: MiniSupabase
) -> None:
    db.tables["player_court_ids"] = []
    assert client.get(f"/api/players/{pid(db, 'Ball')}/court-id").json() is None

    give_pass(db, "Ball")
    client.put("/api/line/pass/court-id", json=CARD, headers=member("Ball"))
    shown = client.get(f"/api/players/{pid(db, 'Ball')}/court-id").json()
    assert shown["active"] is True
    assert shown["gear"]["racket"]["model"] == "ASTROX 88D PRO"

    # the pass ran out: still there, greyed, and no longer theirs to change
    for p in db.tables["passes"]:
        p["ends_at"] = (datetime.now(UTC) - timedelta(days=1)).isoformat()
    shown = client.get(f"/api/players/{pid(db, 'Ball')}/court-id").json()
    assert shown["active"] is False and shown["handle"] == "@ball.bmt"
    assert (
        client.put("/api/line/pass/court-id", json=CARD, headers=member("Ball")).status_code == 403
    )
    assert client.get("/api/line/pass/court-id", headers=member("Ball")).json()["editable"] is False


def test_a_typed_in_item_takes_a_photo_until_it_changes(
    client: TestClient, db: MiniSupabase
) -> None:
    db.tables["player_court_ids"] = []
    give_pass(db, "Ball")
    own = {**CARD, "gear": {"racket": {"brand": "APACS", "model": "Z-ZIGGLER LHI", "custom": True}}}
    client.put("/api/line/pass/court-id", json=own, headers=member("Ball"))

    got = client.post(
        "/api/line/pass/court-id/photo/racket",
        files={"file": ("r.png", png(), "image/png")},
        headers=member("Ball"),
    )
    assert got.status_code == 200
    url = got.json()["card"]["gear"]["racket"]["photo_url"]
    assert url and "/avatars/gear-" in url
    assert len(db.storage_files) == 1

    # saving the same item again keeps it
    again = client.put("/api/line/pass/court-id", json=own, headers=member("Ball")).json()
    assert again["card"]["gear"]["racket"]["photo_url"] == url
    # a catalogue racket instead: the photo and its file go
    client.put("/api/line/pass/court-id", json=CARD, headers=member("Ball"))
    assert (
        client.get("/api/line/pass/court-id", headers=member("Ball")).json()["card"]["gear"][
            "racket"
        ]["photo_url"]
        is None
    )
    assert db.storage_files == {}


def test_catalogue_gear_and_non_images_take_no_photo(client: TestClient, db: MiniSupabase) -> None:
    db.tables["player_court_ids"] = []
    give_pass(db, "Ball")
    client.put("/api/line/pass/court-id", json=CARD, headers=member("Ball"))
    picked = client.post(
        "/api/line/pass/court-id/photo/racket",
        files={"file": ("r.png", png(), "image/png")},
        headers=member("Ball"),
    )
    assert picked.status_code == 409
    own = {**CARD, "gear": {"shoe": {"model": "MY SHOES", "custom": True}}}
    client.put("/api/line/pass/court-id", json=own, headers=member("Ball"))
    bad = client.post(
        "/api/line/pass/court-id/photo/shoe",
        files={"file": ("x.png", b"not an image", "image/png")},
        headers=member("Ball"),
    )
    assert bad.status_code == 400


def test_out_of_range_ratings_are_refused(client: TestClient, db: MiniSupabase) -> None:
    db.tables["player_court_ids"] = []
    give_pass(db, "Ball")
    wild = {**CARD, "ratings": {**CARD["ratings"], "power": 11}}
    assert (
        client.put("/api/line/pass/court-id", json=wild, headers=member("Ball")).status_code == 422
    )


def test_best_run_of_wins_counts_only_their_finished_matches(
    client: TestClient, db: MiniSupabase
) -> None:
    db.tables["player_court_ids"] = []
    give_pass(db, "Ball")
    client.put("/api/line/pass/court-id", json=CARD, headers=member("Ball"))
    me, mate, a, b = pid(db, "Ball"), pid(db, "Bank"), pid(db, "Faa"), pid(db, "Ton")
    results = ["team1", "team1", "team2", "team1", "team1", "team1", "team2"]
    for i, w in enumerate(results):
        db.tables["matches"].append(
            {"id": str(uuid4()), "session_id": SESSION_ID, "status": "completed", "winner": w,
             "team1_player_ids": [me, mate], "team2_player_ids": [a, b],
             "created_at": f"2026-11-15T19:0{i}:00Z", "updated_at": f"2026-11-15T19:0{i}:30Z"}
        )  # fmt: skip
    # unfinished: not counted
    db.tables["matches"].append(
        {"id": str(uuid4()), "session_id": SESSION_ID, "status": "in_progress", "winner": None,
         "team1_player_ids": [me, mate], "team2_player_ids": [a, b],
         "created_at": "2026-11-15T19:09:00Z", "updated_at": "2026-11-15T19:09:00Z"}
    )  # fmt: skip
    assert client.get(f"/api/players/{me}/court-id").json()["best_streak"] == 3
