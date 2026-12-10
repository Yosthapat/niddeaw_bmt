"""Buffet nights: one price however many games, chosen for the whole night
when it is opened; nobody who played no game owes anything; per-game
nights are untouched."""

import os
import sys
from collections.abc import Iterator
from typing import Any
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "..", "tools", "uxlab"))
from minisupabase import MiniSupabase

from app.deps import get_supabase
from app.main import app
from app.security import create_access_token, create_line_token
from app.services import line_checkin

ADMIN_ID = str(uuid4())
LINE = {"Ball": "U" + "a" * 32}


def admin() -> dict[str, str]:
    return {"Authorization": f"Bearer {create_access_token(admin_id=ADMIN_ID, role='admin')}"}


def player(nickname: str, seq: int, **extra: Any) -> dict[str, Any]:
    return {
        "id": str(uuid4()), "nickname": nickname, "member_seq": seq, "elo_score": 1000,
        "elo_level": "beer", "is_active": True, "created_at": "2026-01-01T00:00:00Z", **extra,
    }


@pytest.fixture
def db() -> Iterator[MiniSupabase]:
    people = [player("Ball", 1, line_user_id=LINE["Ball"]), player("Bank", 2), player("Faa", 3),
              player("Ton", 4), player("Mew", 5)]
    fake = MiniSupabase(
        {
            "players": people,
            "admins": [{"id": ADMIN_ID, "username": "admin"}],
            "sessions": [],
            "checkins": [],
            "matches": [],
            "billings": [],
            "admin_activity_log": [],
            "club_settings": [
                {"id": 1, "payment_method": "promptpay", "promptpay_id": "0812345678", "promptpay_type": "phone",
                 "default_court_fee_per_person": 80, "default_shuttlecock_price_per_game": 29,
                 "default_buffet_price": 250},
            ],
        }
    )  # fmt: skip
    app.dependency_overrides[get_supabase] = lambda: fake
    yield fake
    app.dependency_overrides.pop(get_supabase, None)


@pytest.fixture
def client(db: MiniSupabase) -> TestClient:
    return TestClient(app)


def pid(db: MiniSupabase, name: str) -> str:
    return next(str(p["id"]) for p in db.tables["players"] if p["nickname"] == name)


def night(client: TestClient, db: MiniSupabase, **fields: Any) -> str:
    body = {"date": "2026-12-11", "location": "KB", "court_fee_per_person": 80,
            "shuttlecock_price_per_game": 29, **fields}  # fmt: skip
    res = client.post("/api/admin/sessions", json=body, headers=admin())
    assert res.status_code in (200, 201), res.text
    sid = res.json()["id"]
    for name in ("Ball", "Bank", "Faa", "Ton", "Mew"):
        db.tables["checkins"].append({"id": str(uuid4()), "session_id": sid, "player_id": pid(db, name),
                                      "checkin_time": "2026-12-11T12:00:00Z", "checkout_time": None})  # fmt: skip
    # three games for the first four; Mew sits them all out
    for _ in range(3):
        db.tables["matches"].append({
            "id": str(uuid4()), "session_id": sid, "status": "completed", "type": "double", "winner": "team1",
            "team1_player_ids": [pid(db, "Ball"), pid(db, "Bank")],
            "team2_player_ids": [pid(db, "Faa"), pid(db, "Ton")],
            "created_at": "2026-12-11T12:30:00Z",
        })  # fmt: skip
    return str(sid)


def bills(client: TestClient, db: MiniSupabase, sid: str) -> dict[str, float]:
    res = client.post(f"/api/admin/billing/close-session/{sid}", headers=admin())
    assert res.status_code == 200, res.text
    names = {str(p["id"]): p["nickname"] for p in db.tables["players"]}
    return {names[b["player_id"]]: float(b["amount_calc"]) for b in res.json()}


def test_a_buffet_night_bills_one_price_and_nothing_for_no_game(client: TestClient, db: MiniSupabase) -> None:
    sid = night(client, db, buffet_price=250)
    assert client.get("/api/admin/sessions", headers=admin()).json()[0]["buffet_price"] == 250
    assert bills(client, db, sid) == {"Ball": 250, "Bank": 250, "Faa": 250, "Ton": 250, "Mew": 0}


def test_a_per_game_night_is_billed_as_before(client: TestClient, db: MiniSupabase) -> None:
    sid = night(client, db)
    assert "buffet_price" not in db.tables["sessions"][0] or db.tables["sessions"][0]["buffet_price"] is None
    assert bills(client, db, sid)["Ball"] == 80 + 3 * 29


def test_line_shows_the_buffet_price_tonight(client: TestClient, db: MiniSupabase) -> None:
    night(client, db, buffet_price=250)
    db.tables["sessions"][0]["date"] = line_checkin._today().isoformat()
    res = client.get("/api/line/tonight", headers={"Authorization": f"Bearer {create_line_token(LINE['Ball'], 'Ball')}"})
    assert res.status_code == 200, res.text
    body = res.json()
    assert (body["state"], body["games"], body["amount"], body["night"]["buffet_price"]) == ("in", 3, 250, 250)


def test_an_open_night_can_switch_to_buffet_and_back(client: TestClient, db: MiniSupabase) -> None:
    sid = night(client, db)
    res = client.patch(f"/api/admin/sessions/{sid}", json={"buffet_price": 200}, headers=admin())
    assert res.status_code == 200 and res.json()["buffet_price"] == 200
    res = client.patch(f"/api/admin/sessions/{sid}", json={"buffet_price": None}, headers=admin())
    assert res.status_code == 200 and res.json()["buffet_price"] is None


def test_adjusting_the_buffet_price_rebills_unpaid_bills_only(client: TestClient, db: MiniSupabase) -> None:
    sid = night(client, db, buffet_price=250)
    bills(client, db, sid)
    paid = next(b for b in db.tables["billings"] if b["player_id"] == pid(db, "Bank"))
    paid["paid_status"] = "paid"
    res = client.patch(f"/api/admin/sessions/{sid}", json={"buffet_price": 200}, headers=admin())
    assert res.status_code == 200, res.text
    by = {b["player_id"]: b for b in db.tables["billings"]}
    assert float(by[pid(db, "Ball")]["amount_calc"]) == 200
    assert float(by[pid(db, "Bank")]["amount_calc"]) == 250  # paid: left alone
    assert float(by[pid(db, "Mew")]["amount_calc"]) == 0  # played no game
    # back to per game: 80 + 3 × 29
    client.patch(f"/api/admin/sessions/{sid}", json={"buffet_price": None}, headers=admin())
    assert float(next(b for b in db.tables["billings"] if b["player_id"] == pid(db, "Ball"))["amount_calc"]) == 167
