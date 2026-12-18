"""A small in-memory stand-in for supabase-py's PostgREST client.

Used by lab.py to run the real FastAPI app with no Supabase project and no
network, so the UI can be driven end to end — see tools/uxlab/README.md.

Enough of the builder to run the real FastAPI app against: filters are
actually applied, inserts/updates/deletes actually mutate, column
projection is honoured (so a router that reads a column it forgot to
select fails here the way it would against the real API), and
`matches_numbered` is computed the way db/migrations/0025 defines it.
"""

from __future__ import annotations

import itertools
import re
import uuid
from datetime import datetime, timezone
from typing import Any, Callable

Row = dict[str, Any]


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


# shop_orders.order_no is an identity column; the seed uses the first few.
_ORDER_NO = itertools.count(100)


# Columns each table fills in itself, as the schema's defaults do.
AUTO: dict[str, dict[str, Callable[[], Any]]] = {
    "players": {"id": lambda: str(uuid.uuid4()), "created_at": _now},
    "sessions": {"id": lambda: str(uuid.uuid4()), "created_at": _now},
    "checkins": {"id": lambda: str(uuid.uuid4()), "checkin_time": _now},
    "matches": {"id": lambda: str(uuid.uuid4()), "created_at": _now, "updated_at": _now},
    "match_result_flags": {"created_at": _now},
    "billings": {"id": lambda: str(uuid.uuid4()), "updated_at": _now},
    "expenses": {"id": lambda: str(uuid.uuid4()), "created_at": _now},
    "other_income": {"id": lambda: str(uuid.uuid4()), "created_at": _now},
    "sponsors": {"id": lambda: str(uuid.uuid4()), "created_at": _now},
    "locked_pairs": {"id": lambda: str(uuid.uuid4()), "created_at": _now},
    "pairing_history": {"id": lambda: str(uuid.uuid4()), "created_at": _now},
    "passes": {"id": lambda: str(uuid.uuid4()), "starts_at": _now, "created_at": _now},
    "pass_blocks": {"id": lambda: str(uuid.uuid4()), "created_at": _now},
    "pass_styles": {"updated_at": _now},
    "player_court_ids": {"updated_at": _now},
    "admin_activity_log": {"id": lambda: str(uuid.uuid4()), "created_at": _now},
    "products": {"id": lambda: str(uuid.uuid4()), "created_at": _now},
    "line_link_requests": {"id": lambda: str(uuid.uuid4()), "created_at": _now},
    "line_join_requests": {"id": lambda: str(uuid.uuid4()), "created_at": _now},
    "shop_order_items": {"id": lambda: str(uuid.uuid4()), "created_at": _now},
    "credit_packages": {"id": lambda: str(uuid.uuid4()), "created_at": _now},
    "credit_topups": {"id": lambda: str(uuid.uuid4()), "created_at": _now},
    "credit_ledger": {"id": lambda: str(uuid.uuid4()), "created_at": _now},
    "player_credits": {"updated_at": _now},
    "shop_orders": {
        "id": lambda: str(uuid.uuid4()), "order_no": lambda: next(_ORDER_NO),
        "created_at": _now, "updated_at": _now,
    },
}

# Column defaults applied on insert when the caller omits them, mirroring
# the schema so a row inserted here validates like one from Postgres.
DEFAULTS: dict[str, Row] = {
    "players": {
        "avatar_url": None, "elo_score": 1000, "elo_level": "soju", "line_id": None,
        "is_active": True, "dominant_hand": None, "tiktok": None, "instagram": None,
        "quote": None, "games": 0, "wins": 0, "draws": 0, "losses": 0,
        "line_user_id": None, "line_name": None,
    },
    "line_link_requests": {"line_picture": None, "status": "pending", "decided_at": None,
                           "decided_by": None},
    "line_join_requests": {"dominant_hand": None, "instagram": None, "tiktok": None, "quote": None,
                           "photo_url": None, "status": "pending", "player_id": None,
                           "decided_at": None, "decided_by": None},
    "sessions": {"status": "open", "shuttlecock_price_per_game": 0, "line_checkin_code": None,
                 "auto_courts": None, "auto_lookahead": 1},
    "checkins": {"checkout_time": None, "via": "admin"},
    "matches": {
        "sets": None, "winner": None, "status": "in_progress", "court": None,
        "elo_delta_team1": None, "elo_delta_team2": None,
        "reported_by": None, "reported_at": None, "autopilot": False,
    },
    "billings": {"amount_adjusted": None, "paid_status": "unpaid", "promptpay_ref": None,
                 "slip_url": None, "slip_sent_at": None, "slip_rejected_at": None,
                 "game_count": 0, "credit_used": 0},
    "expenses": {"receipt_url": None, "is_paid": False, "paid_at": None, "note": None},
    "other_income": {"slip_url": None, "note": None},
    "admin_activity_log": {"detail": None, "area": "club"},
    "products": {"description": None, "sizes": [], "preorder_closes_on": None,
                 "preorder_delivers_on": None, "image_urls": [], "is_active": True,
                 "sort_order": 0, "size_prices": {}, "name_print_price": None},
    "shop_order_items": {"print_name": None, "print_price": 0},
    "tournament_entrants": {"pass_off": 0},
    "credit_packages": {"is_active": True, "sort_order": 0},
    "credit_topups": {"status": "pending", "slip_url": None, "slip_sent_at": None, "note": None,
                      "decided_at": None},
    "credit_ledger": {"cash": None, "ref_id": None, "note": None, "admin_id": None},
    "player_credits": {"balance": 0},
    "player_badges": {"seen_at": None},
    "quest_settings": {"monthly_target": 20, "synced_key": None},
    "shop_orders": {"status": "pending", "note": None, "player_id": None, "guest_name": None,
                    "guest_phone": None, "pass_discount": 0},
}


class ConstraintError(Exception):
    """What Postgres would refuse: a duplicate key or a failed check."""


def _check(table: str, row: Row, rows: list[Row]) -> None:
    """The few constraints whose refusal the app relies on (0036_credit.sql):
    a balance never below zero, one balance row per member, one waiting
    top-up per member."""
    if table == "player_credits":
        if int(row.get("balance") or 0) < 0:
            raise ConstraintError("player_credits_balance_check")
        if any(r is not row and str(r.get("player_id")) == str(row.get("player_id")) for r in rows):
            raise ConstraintError("player_credits_pkey")
    if table == "credit_topups" and row.get("status") == "pending":
        if any(r is not row and r.get("status") == "pending"
               and str(r.get("player_id")) == str(row.get("player_id")) for r in rows):
            raise ConstraintError("uq_credit_topups_pending")
    if table == "credit_ledger" and int(row.get("balance_after") or 0) < 0:
        raise ConstraintError("credit_ledger_balance_after_check")


class Result:
    def __init__(self, data: list[Row], count: int | None = None) -> None:
        self.data = data
        self.count = len(data) if count is None else count


def _project(row: Row, columns: str | None) -> Row:
    if not columns or columns.strip() == "*":
        return dict(row)
    wanted = [c.strip() for c in columns.split(",") if c.strip()]
    if "*" in wanted:
        return dict(row)
    # A column the caller did not ask for is simply absent, exactly as
    # PostgREST returns it — that is what makes a forgotten column show up.
    return {c: row.get(c) for c in wanted}


def _parse_or(expr: str) -> Callable[[Row], bool]:
    """`or_("a.cs.{x},b.cs.{x}")` — only the handful of operators the app uses."""
    parts = re.findall(r"[^,]+\.[a-z_]+\.(?:\{[^}]*\}|[^,]*)", expr)
    preds: list[Callable[[Row], bool]] = []
    for part in parts:
        col, op, value = part.split(".", 2)
        if op == "cs":                       # array contains
            needle = value.strip("{}")
            preds.append(lambda r, c=col, n=needle: n in (r.get(c) or []))
        elif op == "eq":
            preds.append(lambda r, c=col, v=value: str(r.get(c)) == v)
        elif op == "is":
            preds.append(lambda r, c=col: r.get(c) is None)
        else:  # pragma: no cover - shows up loudly if the app grows one
            raise NotImplementedError(f"or_ operator {op!r}")
    return lambda row: any(p(row) for p in preds)


class Query:
    def __init__(self, db: "MiniSupabase", table: str) -> None:
        self._db = db
        self._table = table
        self._filters: list[Callable[[Row], bool]] = []
        self._columns: str | None = None
        self._count: Any = None
        self._head = False
        self._order: list[tuple[str, bool]] = []
        self._limit: int | None = None
        self._range: tuple[int, int] | None = None
        self._op = "select"
        self._payload: Any = None
        self._on_conflict: str | None = None

    # builders
    def select(self, columns: str = "*", count: Any = None, head: bool = False) -> "Query":
        if self._op == "select":
            self._columns = columns
        self._count, self._head = count, head
        return self

    def insert(self, payload: Any) -> "Query":
        self._op, self._payload = "insert", payload
        return self

    def update(self, payload: Row) -> "Query":
        self._op, self._payload = "update", payload
        return self

    def upsert(self, payload: Any, on_conflict: str | None = None) -> "Query":
        self._op, self._payload, self._on_conflict = "upsert", payload, on_conflict
        return self

    def delete(self) -> "Query":
        self._op = "delete"
        return self

    def eq(self, column: str, value: Any) -> "Query":
        self._filters.append(lambda r: str(r.get(column)) == str(value))
        return self

    def ilike(self, column: str, pattern: str) -> "Query":
        """Case-insensitive match, with % and _ as wildcards.

        Used by the nickname uniqueness check, which validates the name's
        characters before it gets here — so in practice the pattern is a
        plain name and this is an exact match ignoring case. The wildcards
        are translated anyway rather than assumed away.
        """
        import re as _re

        expr = "".join(
            ".*" if ch == "%" else "." if ch == "_" else _re.escape(ch) for ch in pattern
        )
        matcher = _re.compile(f"^{expr}$", _re.IGNORECASE)
        self._filters.append(lambda r: matcher.match(str(r.get(column, ""))) is not None)
        return self

    def neq(self, column: str, value: Any) -> "Query":
        self._filters.append(lambda r: str(r.get(column)) != str(value))
        return self

    def in_(self, column: str, values: list[Any]) -> "Query":
        wanted = {str(v) for v in values}
        self._filters.append(lambda r: str(r.get(column)) in wanted)
        return self

    def contains(self, column: str, values: list[Any]) -> "Query":
        wanted = {str(v) for v in values}
        self._filters.append(lambda r: wanted <= {str(v) for v in r.get(column) or []})
        return self

    def gt(self, column: str, value: Any) -> "Query":
        self._filters.append(lambda r: r.get(column) is not None and str(r[column]) > str(value))
        return self

    def gte(self, column: str, value: Any) -> "Query":
        self._filters.append(lambda r: r.get(column) is not None and str(r[column]) >= str(value))
        return self

    def lt(self, column: str, value: Any) -> "Query":
        self._filters.append(lambda r: r.get(column) is not None and str(r[column]) < str(value))
        return self

    def lte(self, column: str, value: Any) -> "Query":
        self._filters.append(lambda r: r.get(column) is not None and str(r[column]) <= str(value))
        return self

    def is_(self, column: str, value: str) -> "Query":
        if value != "null":  # pragma: no cover
            raise NotImplementedError(f"is_ {value!r}")
        self._filters.append(lambda r: r.get(column) is None)
        return self

    def or_(self, expr: str) -> "Query":
        self._filters.append(_parse_or(expr))
        return self

    def order(self, column: str, desc: bool = False) -> "Query":
        self._order.append((column, desc))
        return self

    def limit(self, n: int) -> "Query":
        self._limit = n
        return self

    def range(self, start: int, end: int) -> "Query":
        self._range = (start, end)
        return self

    # execution
    def _matching(self, rows: list[Row]) -> list[Row]:
        return [r for r in rows if all(f(r) for f in self._filters)]

    def execute(self) -> Result:
        self._db.log.append((self._op, self._table))
        if self._table == "matches_numbered":
            if self._op != "select":  # pragma: no cover - a write to a view
                raise RuntimeError("matches_numbered is a view; writes must target matches")
            rows = self._db.matches_numbered()
        else:
            rows = self._db.tables.setdefault(self._table, [])

        if self._op == "select":
            # Postgres refuses to order by a column the table doesn't have
            # (player_credits has no id), so the stand-in does too.
            if rows:
                known = set(DEFAULTS.get(self._table, {})) | set(AUTO.get(self._table, {}))
                for r in rows:
                    known |= set(r)
                for column, _ in self._order:
                    if column not in known:
                        raise ConstraintError(f'column {self._table}.{column} does not exist')
            found = self._matching(rows)
            total = len(found)
            # Later keys break ties in earlier ones: stable sorts, last key first.
            for column, desc in reversed(self._order):
                found = sorted(found, key=lambda r, c=column: (r.get(c) is None, r.get(c)),
                               reverse=desc)
            if self._range:
                start, end = self._range
                found = found[start : end + 1]
            if self._limit is not None:
                found = found[: self._limit]
            data = [] if self._head else [_project(r, self._columns) for r in found]
            return Result(data, count=total if self._count else None)

        if self._op in {"insert", "upsert"}:
            payloads = self._payload if isinstance(self._payload, list) else [self._payload]
            out: list[Row] = []
            for payload in payloads:
                row = dict(DEFAULTS.get(self._table, {}))
                row.update(payload)
                existing = None
                if self._op == "upsert" and self._on_conflict:
                    keys = [k.strip() for k in self._on_conflict.split(",")]
                    for candidate in rows:
                        if all(str(candidate.get(k)) == str(row.get(k)) for k in keys):
                            existing = candidate
                            break
                if existing is not None:
                    existing.update(payload)
                    out.append(dict(existing))
                    continue
                for column, factory in AUTO.get(self._table, {}).items():
                    row.setdefault(column, factory())
                _check(self._table, row, rows)
                if self._table == "players" and "member_seq" not in row:
                    row["member_seq"] = 1 + max(
                        (int(r.get("member_seq") or 0) for r in rows), default=0
                    )
                rows.append(row)
                out.append(dict(row))
            return Result(out)

        if self._op == "update":
            touched = self._matching(rows)
            for row in touched:
                _check(self._table, {**row, **self._payload}, [r for r in rows if r is not row])
            for row in touched:
                row.update(self._payload)
                if "updated_at" in AUTO.get(self._table, {}):
                    row["updated_at"] = _now()
            return Result([dict(r) for r in touched])

        if self._op == "delete":
            touched = self._matching(rows)
            for row in touched:
                rows.remove(row)
            self._db.cascade(self._table, touched)
            return Result([dict(r) for r in touched])

        raise NotImplementedError(self._op)  # pragma: no cover


class _Bucket:
    def __init__(self, db: "MiniSupabase", name: str) -> None:
        self._db, self._name = db, name

    def upload(self, path: str, contents: bytes, options: Row | None = None) -> None:
        self._db.storage_files[f"{self._name}/{path}"] = len(contents)
        self._db.storage_bytes[f"{self._name}/{path}"] = contents

    def download(self, path: str) -> bytes:
        key = f"{self._name}/{path}"
        if key not in self._db.storage_bytes:
            raise FileNotFoundError(key)
        return self._db.storage_bytes[key]

    def get_public_url(self, path: str) -> str:
        # Same shape as Supabase's, so code that reads a path back out of a
        # public URL works; lab.py serves it, so an uploaded image shows.
        return f"{self._db.public_base}/storage/v1/object/public/{self._name}/{path}"

    def remove(self, paths: list[str]) -> None:
        for path in paths:
            self._db.storage_files.pop(f"{self._name}/{path}", None)
            self._db.storage_bytes.pop(f"{self._name}/{path}", None)


class _Storage:
    def __init__(self, db: "MiniSupabase") -> None:
        self._db = db

    def from_(self, bucket: str) -> _Bucket:
        return _Bucket(self._db, bucket)


class MiniSupabase:
    def __init__(self, tables: dict[str, list[Row]] | None = None) -> None:
        self.tables: dict[str, list[Row]] = tables if tables is not None else {}
        # Seeded rows get the columns' defaults, as rows already in Postgres have.
        for name, seeded in self.tables.items():
            for row in seeded:
                for column, value in DEFAULTS.get(name, {}).items():
                    row.setdefault(column, value)
        self.storage_files: dict[str, int] = {}
        self.storage_bytes: dict[str, bytes] = {}
        self.public_base = "http://storage.test"
        self.storage = _Storage(self)
        self.log: list[tuple[str, str]] = []

    def table(self, name: str) -> Query:
        return Query(self, name)

    def matches_numbered(self) -> list[Row]:
        ordered = sorted(
            self.tables.get("matches", []), key=lambda r: (r.get("created_at"), str(r.get("id")))
        )
        return [dict(row, match_no=i) for i, row in enumerate(ordered, start=1)]

    def cascade(self, table: str, deleted: list[Row]) -> None:
        """`on delete cascade` from the schema, for the rows the app deletes."""
        if table != "sessions":
            return
        gone = {str(r["id"]) for r in deleted}
        for child in ("checkins", "matches", "billings", "pairing_history", "locked_pairs"):
            kept = [r for r in self.tables.get(child, []) if str(r.get("session_id")) not in gone]
            self.tables[child] = kept
