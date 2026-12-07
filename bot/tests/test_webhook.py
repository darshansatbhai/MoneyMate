"""bot/tests/test_webhook.py — FastAPI webhook ke tests (no network).

Endpoint functions ko seedha call karte hain fake Request/application ke saath,
isliye koi HTTP server ya asli Telegram call nahi hoti.
"""

import asyncio
import os
import sys

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

import webhook


class FakeApplication:
    def __init__(self):
        self.bot = object()  # Update.de_json sirf set_bot karta hai
        self.processed = []

    async def process_update(self, update):
        self.processed.append(update)


class FakeRequest:
    def __init__(self, headers=None, payload=None):
        self.headers = headers or {}
        self._payload = payload or {}

    async def json(self):
        return self._payload


UPDATE_PAYLOAD = {
    "update_id": 1,
    "message": {
        "message_id": 10,
        "date": 1700000000,
        "text": "20 ki chai",
        "chat": {"id": 42, "type": "private"},
        "from": {"id": 42, "is_bot": False, "first_name": "Test"},
    },
}


def _run(coro):
    return asyncio.run(coro)


def test_webhook_rejects_missing_secret(monkeypatch):
    app = FakeApplication()
    monkeypatch.setattr(webhook, "application", app)
    monkeypatch.setenv("WEBHOOK_SECRET", "expected-secret")

    response = _run(webhook.telegram_webhook(FakeRequest(payload=UPDATE_PAYLOAD)))

    assert response.status_code == 403
    assert app.processed == []


def test_webhook_rejects_wrong_secret(monkeypatch):
    app = FakeApplication()
    monkeypatch.setattr(webhook, "application", app)
    monkeypatch.setenv("WEBHOOK_SECRET", "expected-secret")

    request = FakeRequest(headers={"X-Telegram-Bot-Api-Secret-Token": "wrong"}, payload=UPDATE_PAYLOAD)
    response = _run(webhook.telegram_webhook(request))

    assert response.status_code == 403
    assert app.processed == []


def test_webhook_processes_update_with_correct_secret(monkeypatch):
    app = FakeApplication()
    monkeypatch.setattr(webhook, "application", app)
    monkeypatch.setenv("WEBHOOK_SECRET", "expected-secret")

    request = FakeRequest(
        headers={"X-Telegram-Bot-Api-Secret-Token": "expected-secret"},
        payload=UPDATE_PAYLOAD,
    )
    response = _run(webhook.telegram_webhook(request))

    assert response.status_code == 200
    assert len(app.processed) == 1
    assert app.processed[0].message.text == "20 ki chai"


def test_health_reports_status_and_commit(monkeypatch):
    monkeypatch.setenv("RENDER_GIT_COMMIT", "abcdef1234567890")
    monkeypatch.setattr(webhook, "storage_status", lambda: "supabase")
    monkeypatch.setattr(webhook, "supabase_host", lambda: "db.example.supabase.co")

    payload = _run(webhook.health_check())

    assert payload["status"] == "ok"
    assert payload["commit"] == "abcdef1"
    assert payload["db"] == "supabase"
    assert payload["db_host"] == "db.example.supabase.co"


def test_health_works_without_render_commit(monkeypatch):
    monkeypatch.delenv("RENDER_GIT_COMMIT", raising=False)
    monkeypatch.setattr(webhook, "storage_status", lambda: "sqlite")
    monkeypatch.setattr(webhook, "supabase_host", lambda: "-")

    payload = _run(webhook.health_check())

    assert payload["commit"] == "local"
