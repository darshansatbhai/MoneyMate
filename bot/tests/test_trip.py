"""bot/tests/test_trip.py — Group trip ledger ka hisaab aur message format."""

import os
import sys

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from trip import format_personal_note, format_trip_summary, settle_up


def test_settle_up_equal_split():
    transfers = settle_up({"Riya": 1200, "Anant": 500, "Papa": 1000})

    assert set(transfers) == {("Anant", "Riya", 300.0), ("Anant", "Papa", 100.0)}


def test_settle_up_needs_two_payers():
    assert settle_up({"Riya": 1200}) == []
    assert settle_up({}) == []


def test_settle_up_even_amounts_have_no_transfers():
    assert settle_up({"A": 500, "B": 500}) == []


def test_format_empty_ledger():
    text = format_trip_summary({"total": 0, "count": 0, "payers": {}})
    assert "khaali" in text
    assert "/trip" not in text


def test_format_summary_shows_total_and_settle():
    text = format_trip_summary(
        {"total": 2700, "count": 3, "payers": {"Riya": 1200, "Anant": 500, "Papa": 1000}}
    )

    assert "Trip kharcha" in text
    assert "2,700.00" in text
    assert "3 entries" in text
    assert "Anant " in text and "Riya" in text
    assert "300.00" in text


def test_format_summary_escapes_names():
    text = format_trip_summary({"total": 100, "count": 1, "payers": {"A & B": 100}})
    assert "A &amp; B" in text


def test_personal_note_mentions_trip_command():
    assert "/trip" in format_personal_note()
