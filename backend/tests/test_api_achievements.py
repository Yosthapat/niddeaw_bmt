"""The Hall of Fame's trophy cabinet: who won what at tournaments outside
the club, managed from the admin screen."""

from __future__ import annotations

import io
from typing import Any
from uuid import uuid4

from fastapi.testclient import TestClient
from PIL import Image

from app.security import create_access_token
from app.services.achievement_service import PHOTO_MAX_PX
from tests.conftest import FakeSupabase

ACH_ID = "33333333-3333-3333-3333-333333333333"
MOREE = "84c9860d-6e2b-4dcd-bacd-efc6792b6b92"
BALLMU = "b3415bc5-4362-470d-a5ed-8892529c8595"


def auth() -> dict[str, str]:
    return {"Authorization": f"Bearer {create_access_token(admin_id=str(uuid4()), role='admin')}"}


def player_row(pid: str, nickname: str) -> dict[str, Any]:
    return {"id": pid, "nickname": nickname, "avatar_url": None, "elo_level": "wine"}


def achievement_row(**overrides: Any) -> dict[str, Any]:
    row = {
        "id": ACH_ID, "event_name": "MUNDEE CUP", "event_date": "2026-12-12", "level": "BGO",
        "place": 2, "player_ids": [MOREE, BALLMU], "guest_names": [],
        "photo_url": "/achievements/mundee-cup-2026-bgo.webp", "created_at": "2026-12-13T00:00:00Z",
    }
    return {**row, **overrides}


def photo(width: int = 3000, height: int = 2000) -> bytes:
    out = io.BytesIO()
    Image.new("RGB", (width, height), (200, 40, 120)).save(out, format="JPEG")
    return out.getvalue()


def test_the_cabinet_names_each_member_in_the_order_they_were_entered(
    client: TestClient, supabase_rows: dict[str, Any]
) -> None:
    supabase_rows["achievements"] = [achievement_row(guest_names=["Pond"])]
    # the players table answers in its own order, not the result's
    supabase_rows["players"] = [player_row(BALLMU, "Ballmu"), player_row(MOREE, "Moree")]
    response = client.get("/api/achievements")
    assert response.status_code == 200
    [item] = response.json()
    assert [p["nickname"] for p in item["players"]] == ["Moree", "Ballmu"]
    assert item["guest_names"] == ["Pond"]
    assert (item["place"], item["level"], item["event_name"]) == (2, "BGO", "MUNDEE CUP")


def test_a_member_deleted_since_is_left_off_the_card(client: TestClient, supabase_rows: dict[str, Any]) -> None:
    supabase_rows["achievements"] = [achievement_row()]
    supabase_rows["players"] = [player_row(MOREE, "Moree")]
    [item] = client.get("/api/achievements").json()
    assert [p["nickname"] for p in item["players"]] == ["Moree"]
    assert item["player_ids"] == [MOREE, BALLMU]


def test_adding_needs_an_admin(client: TestClient, supabase_rows: dict[str, Any]) -> None:
    response = client.post(
        "/api/admin/achievements",
        json={"event_name": "X", "event_date": "2026-12-12", "place": 1, "player_ids": [MOREE]},
    )
    assert response.status_code == 401


def test_adding_a_result(client: TestClient, supabase_spy: FakeSupabase) -> None:
    supabase_spy.tables["players"] = [player_row(MOREE, "Moree"), player_row(BALLMU, "Ballmu")]
    supabase_spy.tables["achievements"] = [achievement_row()]
    response = client.post(
        "/api/admin/achievements",
        json={
            "event_name": "  MUNDEE CUP ", "event_date": "2026-12-12", "level": "BGO",
            "place": 2, "player_ids": [MOREE, BALLMU],
        },
        headers=auth(),
    )
    assert response.status_code == 201
    insert = next(args[0] for name, args, _ in supabase_spy.calls if name == "insert")
    assert insert == {
        "event_name": "MUNDEE CUP", "event_date": "2026-12-12", "level": "BGO", "place": 2,
        "player_ids": [MOREE, BALLMU], "guest_names": [],
    }


def test_nobody_or_too_many_people_is_refused(client: TestClient, supabase_rows: dict[str, Any]) -> None:
    base = {"event_name": "X", "event_date": "2026-12-12", "place": 1}
    nobody = client.post("/api/admin/achievements", json=base, headers=auth())
    assert nobody.status_code == 422
    five = client.post(
        "/api/admin/achievements", json={**base, "guest_names": ["a", "b", "c", "d", "e"]}, headers=auth()
    )
    assert five.status_code == 422
    mixed = client.post(
        "/api/admin/achievements",
        json={**base, "player_ids": [MOREE, BALLMU], "guest_names": ["a", "b", "c"]},
        headers=auth(),
    )
    assert mixed.status_code == 422


def test_a_place_outside_the_bracket_is_refused(client: TestClient, supabase_rows: dict[str, Any]) -> None:
    for place in (0, 17):
        response = client.post(
            "/api/admin/achievements",
            json={"event_name": "X", "event_date": "2026-12-12", "place": place, "guest_names": ["a"]},
            headers=auth(),
        )
        assert response.status_code == 422


def test_someone_who_is_not_a_member_is_refused(client: TestClient, supabase_rows: dict[str, Any]) -> None:
    supabase_rows["players"] = [player_row(MOREE, "Moree")]
    response = client.post(
        "/api/admin/achievements",
        json={"event_name": "X", "event_date": "2026-12-12", "place": 1, "player_ids": [MOREE, BALLMU]},
        headers=auth(),
    )
    assert response.status_code == 400


def test_editing_cannot_leave_nobody(client: TestClient, supabase_rows: dict[str, Any]) -> None:
    supabase_rows["achievements"] = [achievement_row()]
    response = client.patch(f"/api/admin/achievements/{ACH_ID}", json={"player_ids": []}, headers=auth())
    assert response.status_code == 400


def test_a_photo_is_shrunk_and_the_old_one_thrown_away(client: TestClient, supabase_spy: FakeSupabase) -> None:
    old = "https://fake.supabase.co/storage/v1/object/public/achievements/old-abc.jpg"
    supabase_spy.tables["achievements"] = [achievement_row(photo_url=old)]
    supabase_spy.tables["players"] = []
    response = client.post(
        f"/api/admin/achievements/{ACH_ID}/photo",
        files={"file": ("podium.jpg", photo(), "image/jpeg")},
        headers=auth(),
    )
    assert response.status_code == 200
    bucket = supabase_spy.storage.from_("achievements")
    [(path, stored, options)] = bucket.uploaded
    assert path.startswith(f"{ACH_ID}-") and path.endswith(".jpg")
    assert max(Image.open(io.BytesIO(stored)).size) == PHOTO_MAX_PX
    assert options["content-type"] == "image/jpeg"
    assert bucket.removed == [["old-abc.jpg"]]


def test_a_shipped_photo_is_never_deleted_from_the_bucket(client: TestClient, supabase_spy: FakeSupabase) -> None:
    supabase_spy.tables["achievements"] = [achievement_row()]
    response = client.delete(f"/api/admin/achievements/{ACH_ID}", headers=auth())
    assert response.status_code == 204
    assert supabase_spy.storage.from_("achievements").removed == []


def test_not_a_picture_is_refused(client: TestClient, supabase_rows: dict[str, Any]) -> None:
    supabase_rows["achievements"] = [achievement_row()]
    response = client.post(
        f"/api/admin/achievements/{ACH_ID}/photo",
        files={"file": ("notes.txt", b"hello", "text/plain")},
        headers=auth(),
    )
    assert response.status_code == 400


def test_a_profile_gets_only_that_members_trophies(client: TestClient, supabase_rows: dict[str, Any]) -> None:
    other = "44444444-4444-4444-4444-444444444444"
    supabase_rows["achievements"] = [
        achievement_row(),
        achievement_row(id=other, event_name="Other Cup", player_ids=[BALLMU]),
    ]
    supabase_rows["players"] = [player_row(MOREE, "Moree"), player_row(BALLMU, "Ballmu")]
    moree = client.get(f"/api/achievements?player_id={MOREE}").json()
    assert [a["event_name"] for a in moree] == ["MUNDEE CUP"]
    ballmu = client.get(f"/api/achievements?player_id={BALLMU}").json()
    assert len(ballmu) == 2
