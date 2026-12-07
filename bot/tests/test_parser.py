"""
bot/tests/test_parser.py — parser.py ke Hinglish cases (pytest).

Har test ek asli chat line leta hai (chai 20, Rahul ko 500 diye) aur check karta
hai ki amount, type aur category sahi nikle. Chalane ke liye:
`cd bot && pytest tests -q`.
"""

import os
import sys
from datetime import datetime
from zoneinfo import ZoneInfo

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))
from parser import ParsedTransaction, parse_expense_text

KOLKATA_TZ = ZoneInfo("Asia/Kolkata")

def parse_single(text: str) -> ParsedTransaction:
    res = parse_expense_text(text)
    return res[0] if isinstance(res, list) else res

def test_expense_basic():
    res = parse_single("20 ki water bottle")
    assert res.intent == "expense"
    assert res.amount == 20
    assert res.category == "Food"

def test_expense_english():
    res = parse_single("spent 500 on dinner")
    assert res.intent == "expense"
    assert res.amount == 500
    assert res.category == "Food"

def test_lent():
    res = parse_single("aaj 1000 Rahul ko diye")
    assert res.intent == "lent"
    assert res.amount == 1000
    assert res.person.lower() == "rahul"

def test_settle_received():
    res = parse_single("Rahul ne 800 wapis diye")
    assert res.intent == "settle_received"
    assert res.amount == 800
    assert res.person.lower() == "rahul"

def test_settle_paid():
    res = parse_single("maine Rahul ko 300 wapis diye")
    assert res.intent == "settle_paid"
    assert res.amount == 300
    assert res.person.lower() == "rahul"

def test_borrowed():
    res = parse_single("Rahul se 200 liye")
    assert res.intent == "borrowed"
    assert res.amount == 200
    assert res.person.lower() == "rahul"

def test_income():
    res = parse_single("salary aayi 50000")
    assert res.intent == "income"
    assert res.amount == 50000

def test_travel():
    res = parse_single("uber 300")
    assert res.intent == "expense"
    assert res.amount == 300
    assert res.category == "Travel"

def test_shopping():
    res = parse_single("shopping ki pantaloons se 2500")
    assert res.intent == "expense"
    assert res.amount == 2500
    assert res.category == "Shopping"

def test_bills():
    res = parse_single("bijli bill 1200")
    assert res.intent == "expense"
    assert res.amount == 1200
    assert res.category == "Bills"

def test_health():
    res = parse_single("medical fees 500")
    assert res.intent == "expense"
    assert res.amount == 500
    assert res.category == "Health"

def test_entertainment():
    res = parse_single("movie 300")
    assert res.intent == "expense"
    assert res.amount == 300
    assert res.category == "Entertainment"

def test_needs_clarification():
    res = parse_single("dinner ka bill diya")
    assert res.intent == "expense"
    assert res.needs_clarification is True
    assert res.question is not None

def test_needs_clarification_person():
    res = parse_single("diye 500")
    assert res.intent == "lent"
    assert res.needs_clarification is True
    assert res.question is not None

def test_complex():
    res = parse_single("got 500 from mom")
    assert res.intent in ["income", "borrowed"]
    assert res.amount == 500
def test_gemini_date_number_is_not_saved_as_amount(monkeypatch):
    """Gemini galti se "30 november" ka 30 amount bana de, tab bhi 2565 hi save ho."""
    import parser as parser_module

    class FakeResponse:
        text = (
            '{"transactions": [{"intent": "expense", "amount": 30, "category": "Bills",'
            ' "note": "Papa louise bill", "date": null, "needs_clarification": false}]}'
        )

    class FakeModels:
        def generate_content(self, **kwargs):
            return FakeResponse()

    class FakeClient:
        models = FakeModels()

    monkeypatch.setattr(parser_module, "client", FakeClient())

    ref = datetime(2026, 12, 1, 19, 23, tzinfo=KOLKATA_TZ).isoformat()
    txs = parse_expense_text("30 november ko 2565 bill hua Papa louise me", ref)
    assert len(txs) == 1
    assert txs[0].amount == 2565
    assert txs[0].date is not None
    assert datetime.fromisoformat(txs[0].date).date() == datetime(2026, 11, 30).date()
def test_guard_fixes_only_the_bad_entry(monkeypatch):
    """Ek entry ka amount date number ho to baaki Gemini entries girni nahi chahiye."""
    import parser as parser_module

    class FakeResponse:
        text = (
            '{"transactions": ['
            '{"intent": "expense", "amount": 30, "category": "Food", "note": "chai",'
            ' "date": "2026-11-30T12:00:00", "needs_clarification": false},'
            '{"intent": "expense", "amount": 500, "category": "Travel", "note": "petrol",'
            ' "date": null, "needs_clarification": false}'
            ']}'
        )

    class FakeModels:
        def generate_content(self, **kwargs):
            return FakeResponse()

    class FakeClient:
        models = FakeModels()

    monkeypatch.setattr(parser_module, "client", FakeClient())

    ref = datetime(2026, 12, 1, 19, 23, tzinfo=KOLKATA_TZ).isoformat()
    # Newline chunking ki wajah se fallback sirf pehla hissa padh pata hai; phir bhi
    # doosri Gemini entry (petrol 500) bachni chahiye.
    txs = parse_expense_text("30 November ko 30 ka chai\nPetrol 500", ref)
    assert [t.amount for t in txs] == [30, 500]
    assert txs[1].note == "petrol"

def test_generate_chat_reply_returns_stripped_text(monkeypatch):
    import parser as parser_module

    class FakeResponse:
        text = "  Chai pi lo, phir kaam 🙂  "

    class FakeModels:
        def generate_content(self, **kwargs):
            return FakeResponse()

    class FakeClient:
        models = FakeModels()

    monkeypatch.setattr(parser_module, "client", FakeClient())

    assert parser_module.generate_chat_reply("kaise ho", "2026-12-07T10:00:00", "Test") == (
        "Chai pi lo, phir kaam 🙂"
    )


def test_generate_chat_reply_returns_none_on_failure(monkeypatch):
    import parser as parser_module

    class FakeModels:
        def generate_content(self, **kwargs):
            raise RuntimeError("quota exceeded")

    class FakeClient:
        models = FakeModels()

    monkeypatch.setattr(parser_module, "client", FakeClient())

    assert parser_module.generate_chat_reply("kaise ho") is None


def test_generate_chat_reply_without_client(monkeypatch):
    import parser as parser_module

    monkeypatch.setattr(parser_module, "client", None)
    assert parser_module.generate_chat_reply("kaise ho") is None

def test_generate_chat_reply_is_limited_to_three_lines(monkeypatch):
    import parser as parser_module

    class FakeResponse:
        text = "line one\nline two\n\nline three\nline four\nline five"

    class FakeModels:
        def generate_content(self, **kwargs):
            return FakeResponse()

    class FakeClient:
        models = FakeModels()

    monkeypatch.setattr(parser_module, "client", FakeClient())
    reply = parser_module.generate_chat_reply("kuch bhi")

    assert reply == "line one\nline two\nline three"


def test_limit_reply_lines_caps_characters():
    import parser as parser_module

    long_reply = "a" * 500
    trimmed = parser_module._limit_reply_lines(long_reply)

    assert len(trimmed) <= 303
    assert trimmed.endswith("...")


def test_amount_sum_is_collapsed_before_gemini(monkeypatch):
    """Gemini ko '300 + 350 rs' nahi, '650 rs' jana chahiye."""
    import parser as parser_module

    captured = {}

    class FakeResponse:
        text = '{"transactions": []}'

    class FakeModels:
        def generate_content(self, **kwargs):
            captured["prompt"] = kwargs["contents"]
            return FakeResponse()

    class FakeClient:
        models = FakeModels()

    monkeypatch.setattr(parser_module, "client", FakeClient())
    parser_module.parse_expense_text("Mummy se recharge ke 300 + 350 rs wapis mile", "2026-12-07T19:00:00")

    assert "650" in captured["prompt"]
    assert "300 + 350" not in captured["prompt"]
