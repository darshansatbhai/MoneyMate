"""
bot/tests/test_statement.py — Statement ke calculation tests (pytest).

format_inr (rupee formatting), date range (week/month) aur HTML me numbers sahi
bhar rahe hain ya nahi — yahi check hota hai. Chromium/Playwright is test me
nahi chalta, isliye ye fast hai.
"""

import os
import sys
import pytest
from datetime import datetime

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))
from statement_service import format_inr, get_statement_date_range, build_statement_html, KOLKATA_TZ

def test_format_inr():
    assert format_inr(0) == "₹0"
    assert format_inr(25) == "₹25"
    assert format_inr(1079) == "₹1,079"
    assert format_inr(100000) == "₹1,00,000"
    assert format_inr(1234567) == "₹12,34,567"
    assert format_inr(99.99) == "₹99.99"
    assert format_inr(-1500) == "-₹1,500"

def test_get_statement_date_range():
    start, end, label = get_statement_date_range("today")
    assert "Aaj" in label
    assert start < end

    start_w, end_w, label_w = get_statement_date_range("week")
    assert start_w < end_w

    start_m, end_m, label_m = get_statement_date_range("month")
    assert start_m < end_m

def test_build_statement_html():
    now = datetime.now(KOLKATA_TZ)
    sample_data = {
        "period": "Test Period",
        "total_kharcha": "₹1,500",
        "given": "₹500",
        "received": "₹200",
        "pending": "₹300",
        "entry_count": 2,
        "generated_at": now.strftime("%d %b %Y, %I:%M %p"),
        "transactions": [
            {"amount": 1000, "transaction_type": "expense", "category": "Food", "description": "Dinner", "created_at": now.isoformat()},
            {"amount": 500, "transaction_type": "lent", "category": "Udhaar", "description": "Rahul ko diya", "created_at": now.isoformat()}
        ],
        "pending_items": [
            {"person": "Rahul", "balance": 500.0}
        ]
    }
    html = build_statement_html(sample_data)
    assert "Test Period" in html
    assert "₹1,500" in html
    assert "Dinner" in html
    assert "Rahul se lena baaki hai" in html
    assert "₹500 pending" in html

def test_prev_month_range_includes_parsed_date(monkeypatch):
    # Bug #5: 1 Dec par parse hua 30 Nov entry previous-month window me aana chahiye,
    # current month me nahi.
    import statement_service
    from hinglish_engine import parse_hinglish_message

    fixed = datetime(2026, 12, 1, 19, 23, tzinfo=KOLKATA_TZ)
    monkeypatch.setattr(statement_service, "get_now_ist", lambda: fixed)

    start, end, label = statement_service.get_statement_date_range("prev_month")
    assert start.startswith("2026-11-01")
    assert end.startswith("2026-11-30")
    assert label == "November 2026"

    tx_date = parse_hinglish_message("30 november ko 2565 bill", fixed.isoformat())[0]["date"]
    dt = datetime.fromisoformat(tx_date)
    assert datetime.fromisoformat(start) <= dt <= datetime.fromisoformat(end)

    c_start, c_end, _ = statement_service.get_statement_date_range("month")
    assert not (datetime.fromisoformat(c_start) <= dt <= datetime.fromisoformat(c_end))
