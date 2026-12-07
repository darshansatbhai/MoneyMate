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

def test_greet_rejects_wrong_secret(monkeypatch):
    monkeypatch.setattr(webhook, "application", FakeApplication())
    monkeypatch.setenv("GREET_SECRET", "g-secret")
    monkeypatch.delenv("WEBHOOK_SECRET", raising=False)

    response = _run(webhook.send_greetings(FakeRequest(headers={"X-Greet-Secret": "wrong"})))

    assert response.status_code == 403


def test_greet_runs_scheduler(monkeypatch):
    class App:
        bot = object()

    monkeypatch.setattr(webhook, "application", App())
    monkeypatch.setenv("GREET_SECRET", "g-secret")

    async def _fake_scheduler(bot):
        return {"slot": "morning", "sent": 2}

    monkeypatch.setattr(webhook, "send_due_greetings", _fake_scheduler)

    result = _run(webhook.send_greetings(FakeRequest(headers={"X-Greet-Secret": "g-secret"})))

    assert result["sent"] == 2


def test_greet_returns_503_when_bot_not_ready(monkeypatch):
    monkeypatch.setattr(webhook, "application", None)
    monkeypatch.setenv("GREET_SECRET", "g-secret")

    response = _run(webhook.send_greetings(FakeRequest(headers={"X-Greet-Secret": "g-secret"})))

    assert response.status_code == 503


def test_greet_falls_back_to_webhook_secret(monkeypatch):
    class App:
        bot = object()

    monkeypatch.setattr(webhook, "application", App())
    monkeypatch.delenv("GREET_SECRET", raising=False)
    monkeypatch.setenv("WEBHOOK_SECRET", "same-secret")

    async def _fake_scheduler(bot):
        return {"slot": "evening", "sent": 1}

    monkeypatch.setattr(webhook, "send_due_greetings", _fake_scheduler)

    result = _run(webhook.send_greetings(FakeRequest(headers={"X-Greet-Secret": "same-secret"})))

    assert result["sent"] == 1
