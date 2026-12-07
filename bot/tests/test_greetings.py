"""bot/tests/test_greetings.py — Good morning/afternoon/evening/night scheduler.

Koi network call nahi: bot fake hai aur db functions monkeypatch hote hain.
"""

import asyncio
import os
import sys
from datetime import datetime
from zoneinfo import ZoneInfo

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

import db
import greetings

KOLKATA = ZoneInfo("Asia/Kolkata")


class FakeBot:
    def __init__(self, fail_for=()):
        self.sent = []
        self.fail_for = set(fail_for)

    async def send_message(self, chat_id, text):
        if chat_id in self.fail_for:
            raise RuntimeError("Forbidden: bot was blocked by the user")
        self.sent.append((chat_id, text))


def _at(hour, minute=0):
    return datetime(2026, 12, 7, hour, minute, tzinfo=KOLKATA)


def test_greeting_slots_follow_ist_windows():
    assert greetings.greeting_slot(_at(7)) == "morning"
    assert greetings.greeting_slot(_at(11, 59)) == "morning"
    assert greetings.greeting_slot(_at(13)) == "afternoon"
    assert greetings.greeting_slot(_at(18, 30)) == "evening"
    assert greetings.greeting_slot(_at(22)) == "night"
    assert greetings.greeting_slot(_at(3)) is None
    assert greetings.greeting_slot(_at(6, 59)) is None


def test_build_greeting_uses_name():
    text = greetings.build_greeting("Darshan", "morning")
    assert "Darshan" in text
    assert "morning" not in text.lower() or "good morning" in text.lower()


def test_build_greeting_falls_back_to_dost():
    assert "dost" in greetings.build_greeting("", "night")


def test_send_due_greetings_sends_only_due_users(monkeypatch):
    users = [
        {"id": "u1", "telegram_id": 1, "name": "A", "last_greeting": None, "greetings_enabled": True},
        {"id": "u2", "telegram_id": 2, "name": "B", "last_greeting": "2026-12-07", "greetings_enabled": True},
        {"id": "u3", "telegram_id": 3, "name": "C", "last_greeting": None, "greetings_enabled": False},
        {"id": "u4", "telegram_id": 4, "name": "D", "last_greeting": None, "greetings_enabled": True},
    ]
    marked = []
    monkeypatch.setattr(db, "get_greeting_users", lambda: users)
    monkeypatch.setattr(db, "mark_greeted", lambda uid, day: marked.append((uid, day)))

    bot = FakeBot()
    result = asyncio.run(greetings.send_due_greetings(bot, _at(8)))

    assert result["slot"] == "morning"
    assert result["total"] == 4
    assert result["sent"] == 2
    assert result["skipped"] == 2
    assert [chat_id for chat_id, _ in bot.sent] == [1, 4]
    assert marked == [("u1", "2026-12-07"), ("u4", "2026-12-07")]


def test_send_due_greetings_counts_blocked_users(monkeypatch):
    users = [
        {"id": "u1", "telegram_id": 1, "name": "A", "last_greeting": None, "greetings_enabled": True},
        {"id": "u2", "telegram_id": 2, "name": "B", "last_greeting": None, "greetings_enabled": True},
    ]
    marked = []
    monkeypatch.setattr(db, "get_greeting_users", lambda: users)
    monkeypatch.setattr(db, "mark_greeted", lambda uid, day: marked.append(uid))

    result = asyncio.run(greetings.send_due_greetings(FakeBot(fail_for=(1,)), _at(8)))

    assert result["sent"] == 1
    assert result["failed"] == 1
    assert marked == ["u2"]


def test_send_due_greetings_outside_window_does_nothing(monkeypatch):
    def _boom():
        raise AssertionError("window ke bahar DB query nahi honi chahiye")

    monkeypatch.setattr(db, "get_greeting_users", _boom)

    result = asyncio.run(greetings.send_due_greetings(FakeBot(), _at(3)))

    assert result["slot"] is None
    assert result["sent"] == 0
    assert result["reason"] == "outside_windows"
