"""
bot/tests/test_db.py — schema drift aur read failures ke tests.

Do cheezein pakadni hain:
1. Live table me deleted_at column na ho to bhi statement rows dikhe (filter skip).
2. Column missing ho to Undo entry permanently delete na kare, aur Supabase read
   fail ho to "koi entry nahi mili" ki jagah asli error surface ho.
"""

import os
import sys
import time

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
        self.state["updated"] = True
        return self

    def delete(self, *a, **k):
        self.state["deleted"] = True
        return self

    def execute(self):
        return _Resp(self.rows)


class _Client:
    def __init__(self, rows, supports_deleted_at):
        self.rows = rows
        self.supports = supports_deleted_at
        self.state = {"filtered": False, "updated": False, "deleted": False}

    def table(self, name):
        return _Query(self.rows, self.supports, self.state)


class _FailingQuery:
    def __init__(self, error):
        self.error = error

    def select(self, *a, **k):
        return self

    def eq(self, *a, **k):
        return self

    def is_(self, *a, **k):
        return self

    def gte(self, *a, **k):
        return self

    def lte(self, *a, **k):
        return self

    def order(self, *a, **k):
        return self

    def limit(self, *a, **k):
        return self

    def execute(self):
        raise self.error


class _FailingClient:
    def __init__(self, error):
        self.error = error

    def table(self, name):
        return _FailingQuery(self.error)


def _reset_db(monkeypatch, rows, supports):
    client = _Client(rows, supports)
    monkeypatch.setattr(db, "supabase", client)
    monkeypatch.setattr(db, "_deleted_at_col", {"value": None, "checked_at": 0.0})
    monkeypatch.setattr(db, "_last_read_error", {"at": 0.0, "message": ""})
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


def test_undo_never_hard_deletes_without_deleted_at_column(monkeypatch):
    """Column missing ho to Undo block ho — entry permanently delete na ho."""
    client = _reset_db(monkeypatch, [{"id": "tx-9", "amount": 30}], supports=False)
    result = db.soft_delete_latest_transaction("user-1")
    assert result["blocked"] is True
    assert client.state["deleted"] is False
    assert client.state["updated"] is False


def test_undo_uses_soft_delete_when_column_exists(monkeypatch):
    client = _reset_db(monkeypatch, [{"id": "tx-9", "amount": 30}], supports=True)
    result = db.soft_delete_latest_transaction("user-1")
    assert result["id"] == "tx-9"
    assert client.state["updated"] is True
    assert client.state["deleted"] is False


def test_read_failure_is_reported_instead_of_empty_list(monkeypatch):
    """Supabase read fail ho to warning mile, taaki 'koi entry nahi mili' na dikhe."""
    monkeypatch.setattr(db, "supabase", _FailingClient(RuntimeError("connection reset by peer")))
    monkeypatch.setattr(db, "_deleted_at_col", {"value": True, "checked_at": time.time()})
    monkeypatch.setattr(db, "_last_read_error", {"at": 0.0, "message": ""})

    rows = db.get_transactions_in_range(
        "user-1",
        "2026-11-01T00:00:00+05:30",
        "2026-11-30T23:59:59.999999+05:30",
    )
    assert rows == []
    warn = db.read_error_warning()
    assert "Supabase read fail" in warn
    assert "connection reset" in warn


def test_no_read_error_warning_when_everything_is_fine(monkeypatch):
    _reset_db(monkeypatch, [{"id": "tx-1"}], supports=True)
    db.get_transactions_in_range(
        "user-1",
        "2026-11-01T00:00:00+05:30",
        "2026-11-30T23:59:59.999999+05:30",
    )
    assert db.read_error_warning() == ""
