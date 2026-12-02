"""
bot/tests/test_db.py — deleted_at column ke bina bhi reads chalne chahiye.

Live Supabase table me deleted_at column nahi tha, isliye har "deleted_at IS NULL"
query error de rahi thi aur statement khaali dikh raha tha. Ye tests wahi case
pakadte hain (fake client, koi network nahi).
"""

import os
import sys

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))
import db


class _Resp:
    def __init__(self, data):
        self.data = data


class _Query:
    def __init__(self, rows, supports_deleted_at, state):
        self.rows = rows
        self.supports = supports_deleted_at
        self.state = state

    def select(self, *cols, **kwargs):
        if not self.supports and cols and "deleted_at" in str(cols[0]):
            raise Exception("{'code': '42703', 'message': 'column transactions.deleted_at does not exist'}")
        return self

    def eq(self, *a, **k):
        return self

    def is_(self, col, val):
        if col == "deleted_at":
            if not self.supports:
                raise Exception("{'code': '42703', 'message': 'column transactions.deleted_at does not exist'}")
            self.state["filtered"] = True
        return self

    def gte(self, *a, **k):
        return self

    def lte(self, *a, **k):
        return self

    def order(self, *a, **k):
        return self

    def limit(self, *a, **k):
        return self

    def update(self, *a, **k):
        return self

    def delete(self, *a, **k):
        return self

    def execute(self):
        return _Resp(self.rows)


class _Client:
    def __init__(self, rows, supports_deleted_at):
        self.rows = rows
        self.supports = supports_deleted_at
        self.state = {"filtered": False}

    def table(self, name):
        return _Query(self.rows, self.supports, self.state)


def _reset_db(monkeypatch, rows, supports):
    client = _Client(rows, supports)
    monkeypatch.setattr(db, "supabase", client)
    monkeypatch.setattr(db, "_deleted_at_col", {"value": None, "checked_at": 0.0})
    return client


def test_range_query_works_without_deleted_at_column(monkeypatch):
    """Column missing ho to filter skip ho, warna statement khaali dikhta hai."""
    client = _reset_db(monkeypatch, [{"id": "tx-1", "amount": 2565}], supports=False)
    rows = db.get_transactions_in_range(
        "user-1",
        "2026-11-01T00:00:00+05:30",
        "2026-11-30T23:59:59.999999+05:30",
    )
    assert [r["id"] for r in rows] == ["tx-1"]
    assert client.state["filtered"] is False


def test_range_query_filters_deleted_rows_when_column_exists(monkeypatch):
    """Column ho to purana behaviour (soft-deleted rows chhodo) hi chale."""
    client = _reset_db(monkeypatch, [{"id": "tx-2", "amount": 100}], supports=True)
    rows = db.get_transactions_in_range(
        "user-1",
        "2026-11-01T00:00:00+05:30",
        "2026-11-30T23:59:59.999999+05:30",
    )
    assert [r["id"] for r in rows] == ["tx-2"]
    assert client.state["filtered"] is True
