"""
bot/tests/test_hinglish_engine.py — Hinglish engine ke tests (pytest).

Rule-based parser (hinglish_engine.py) ke edge cases: Hindi numbers, split bill,
discount, udhaar, multi-item messages. Ye AI ke bina chalte hain, isliye na
internet chahiye na GEMINI_API_KEY.
"""

import os
import sys
from datetime import datetime

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))
from hinglish_engine import KOLKATA_TZ, collapse_amount_sums, explicit_date_numbers, parse_hinglish_message


def test_hindi_spoken_numbers():
    res = parse_hinglish_message("dedh sau ki coffee")[0]
    assert res["amount"] == 150
    assert res["category"] == "Food"
    assert res["intent"] == "expense"

    res = parse_hinglish_message("dhai hazaar ka restaurant bill")[0]
    assert res["amount"] == 2500
    assert res["category"] == "Food"

    res = parse_hinglish_message("sawa sau ka recharge")[0]
    assert res["amount"] == 125
    assert res["category"] == "Bills"

    res = parse_hinglish_message("ek lakh car service")[0]
    assert res["amount"] == 100000
    assert res["category"] == "Travel"

def test_slang_k_l_notation():
    res = parse_hinglish_message("50k salary aayi")[0]
    assert res["amount"] == 50000
    assert res["intent"] == "income"
    assert res["category"] == "Salary"

    res = parse_hinglish_message("2.5k petrol bharwaya")[0]
    assert res["amount"] == 2500
    assert res["category"] == "Travel"

def test_split_bill_detection():
    # 4 people
    res = parse_hinglish_message("Dinner 1200 hum 4 log the")[0]
    assert res["amount"] == 300
    assert "Split among 4" in res["note"]

    # 2 people sharing
    res = parse_hinglish_message("Auto 120 hum dono ne share kiya")[0]
    assert res["amount"] == 60
    assert "Shared equally" in res["note"]

    # Split among 3
    res = parse_hinglish_message("Goa hotel 9000 split among 3")[0]
    assert res["amount"] == 3000

def test_discount_and_tip():
    # Discount
    res = parse_hinglish_message("2000 ke shoes 400 discount mila")[0]
    assert res["amount"] == 1600
    assert res["category"] == "Shopping"
    assert "discount" in res["note"]

    # Tip
    res = parse_hinglish_message("500 dinner 50 tip di")[0]
    assert res["amount"] == 550
    assert "tip" in res["note"]

def test_quantity_vs_price():
    # 2 litre petrol 210 rs -> price 210, not 2
    res = parse_hinglish_message("2 litre petrol 210 rs")[0]
    assert res["amount"] == 210
    assert "2 litre" in res["note"]
    assert res["category"] == "Travel"

    # 5 kg aata 220
    res = parse_hinglish_message("5 kg aata 220 ka")[0]
    assert res["amount"] == 220
    assert "5 kg" in res["note"]

    # 2 plate momos 120
    res = parse_hinglish_message("2 plate momos 120")[0]
    assert res["amount"] == 120
    assert "2 plate" in res["note"]

def test_domestic_staff_salary_not_udhaar():
    # Maid ko 2500 diye -> Expense, NOT Udhaar lent!
    res = parse_hinglish_message("Maid ko 2500 diye")[0]
    assert res["intent"] == "expense"
    assert res["amount"] == 2500
    assert res["category"] == "Bills"
    assert res["person"] is None

    # Cook ko 4000 salary di
    res = parse_hinglish_message("Cook ko 4000 salary di")[0]
    assert res["intent"] == "expense"
    assert res["amount"] == 4000

    # Driver ko 500 diye
    res = parse_hinglish_message("Driver ko 500 diye")[0]
    assert res["intent"] == "expense"
    assert res["amount"] == 500

def test_family_gift_and_pocket_money():
    # Papa ne 5000 bheje -> Income
    res = parse_hinglish_message("Papa ne 5000 bheje")[0]
    assert res["intent"] == "income"
    assert res["amount"] == 5000
    assert res["person"].lower() == "papa"

    # Mummy ne 2000 diye -> Income
    res = parse_hinglish_message("Mummy ne 2000 diye")[0]
    assert res["intent"] == "income"
    assert res["amount"] == 2000
    assert res["person"].lower() == "mummy"

def test_self_transfer_atm():
    # ATM cash withdrawal -> self_transfer
    res = parse_hinglish_message("ATM se 2000 nikale")[0]
    assert res["intent"] == "self_transfer"
    assert res["amount"] == 2000
    assert res["category"] == "Transfer"

    # Wallet load
    res = parse_hinglish_message("Paytm wallet me 1000 dale")[0]
    assert res["intent"] == "self_transfer"
    assert res["amount"] == 1000

def test_emi_and_loans():
    res = parse_hinglish_message("Bike ki emi 3200 bhari")[0]
    assert res["intent"] == "expense"
    assert res["amount"] == 3200
    assert res["category"] == "Bills"

    res = parse_hinglish_message("Credit card bill 8500 pay kiya")[0]
    assert res["intent"] == "expense"
    assert res["amount"] == 8500
    assert res["category"] == "Bills"

def test_subscriptions():
    res = parse_hinglish_message("Netflix recharge 649")[0]
    assert res["intent"] == "expense"
    assert res["amount"] == 649
    assert res["category"] == "Entertainment"

    res = parse_hinglish_message("Spotify premium 119")[0]
    assert res["intent"] == "expense"
    assert res["amount"] == 119
    assert res["category"] == "Entertainment"

def test_rituals_and_donations():
    res = parse_hinglish_message("Mandir me daan 101 diya")[0]
    assert res["intent"] == "expense"
    assert res["amount"] == 101
    assert res["category"] == "Other"

    res = parse_hinglish_message("Shagun ka lifafa 501 diya")[0]
    assert res["intent"] == "expense"
    assert res["amount"] == 501

def test_investments():
    res = parse_hinglish_message("Groww SIP 2000 kata")[0]
    assert res["intent"] == "investment"
    assert res["amount"] == 2000
    assert res["category"] == "Investment"

    res = parse_hinglish_message("Gold 5000 ka kharida")[0]
    assert res["intent"] == "investment"
    assert res["amount"] == 5000

def test_multi_item_batch():
    batch = parse_hinglish_message("100 petrol, 20 chai aur 350 lunch")
    assert len(batch) == 3
    assert batch[0]["amount"] == 100
    assert batch[0]["category"] == "Travel"
    assert batch[1]["amount"] == 20
    assert batch[1]["category"] == "Food"
    assert batch[2]["amount"] == 350
    assert batch[2]["category"] == "Food"

def test_udhaar_dena_vs_lena():
    # User owes someone (Borrowed / Liability):
    res = parse_hinglish_message("Mujhe pratham ko 7800 dena hai jo baki hai !")[0]
    assert res["intent"] == "borrowed"
    assert res["amount"] == 7800
    assert res["person"].lower() == "pratham"

    # Someone owes user (Lent / Asset):
    res = parse_hinglish_message("pratham se 7800 lena hai jo baki hai !")[0]
    assert res["intent"] == "lent"
    assert res["amount"] == 7800
    assert res["person"].lower() == "pratham"

    # Settle paid
    res = parse_hinglish_message("maine Rahul ko 300 wapis diye")[0]
    assert res["intent"] == "settle_paid"
    assert res["amount"] == 300
    assert res["person"].lower() == "rahul"

    # Settle received
    res = parse_hinglish_message("Rahul ne 800 wapis diye")[0]
    assert res["intent"] == "settle_received"
    assert res["amount"] == 800
    assert res["person"].lower() == "rahul"

def test_relative_date_resolution():
    ref_time = datetime(2026, 10, 27, 12, 0, 0, tzinfo=KOLKATA_TZ)
    ref_iso = ref_time.isoformat()

    # Kal (1 day ago)
    res = parse_hinglish_message("kal 200 ka petrol", current_time_str=ref_iso)[0]
    assert res["amount"] == 200
    assert res["date"] is not None
    dt = datetime.fromisoformat(res["date"])
    assert (ref_time.date() - dt.date()).days == 1

    # Parso (2 days ago)
    res = parse_hinglish_message("parso 500 dinner", current_time_str=ref_iso)[0]
    assert res["amount"] == 500
    assert res["date"] is not None
    dt = datetime.fromisoformat(res["date"])
    assert (ref_time.date() - dt.date()).days == 2

def test_explicit_date_vs_amount():
    # Bug #1: "30 november" ka 30 amount nahi, date hai. Amount 2565 / 1130 hona chahiye.
    ref = datetime(2026, 12, 1, 19, 23, tzinfo=KOLKATA_TZ)
    res = parse_hinglish_message(
        "30 november Ko 2565 Bill hua Papa louise me.. and 29 november ko 1130 bill hua BaghOne Restourant Me !",
        current_time_str=ref.isoformat(),
    )
    assert len(res) == 2
    assert res[0]["amount"] == 2565
    assert res[1]["amount"] == 1130
    assert datetime.fromisoformat(res[0]["date"]).date() == datetime(2026, 11, 30).date()
    assert datetime.fromisoformat(res[1]["date"]).date() == datetime(2026, 11, 29).date()

def test_explicit_date_month_first():
    ref = datetime(2026, 12, 1, 10, 0, tzinfo=KOLKATA_TZ)
    res = parse_hinglish_message("november 30 ko 2565 bill", current_time_str=ref.isoformat())[0]
    assert res["amount"] == 2565
    assert datetime.fromisoformat(res["date"]).date() == datetime(2026, 11, 30).date()

def test_ordinal_day_date():
    ref = datetime(2026, 10, 15, 12, 0, tzinfo=KOLKATA_TZ)
    res = parse_hinglish_message("1st ko 100 petrol, 2nd ko 200 coffee", current_time_str=ref.isoformat())
    assert len(res) == 2
    assert res[0]["amount"] == 100
    assert datetime.fromisoformat(res[0]["date"]).date() == datetime(2026, 10, 1).date()
    assert res[1]["amount"] == 200
    assert datetime.fromisoformat(res[1]["date"]).date() == datetime(2026, 10, 2).date()

def test_explicit_date_with_trailing_year():
    # "30 november 2025" -> saal bhi date ka hissa hai, amount nahi.
    ref = datetime(2026, 12, 2, 10, 0, tzinfo=KOLKATA_TZ)
    res = parse_hinglish_message("30 november 2025 ko 2565 bill", current_time_str=ref.isoformat())[0]
    assert res["amount"] == 2565
    assert datetime.fromisoformat(res["date"]).date() == datetime(2025, 11, 30).date()

def test_numeric_date_not_amount():
    ref = datetime(2026, 12, 2, 10, 0, tzinfo=KOLKATA_TZ)

    res = parse_hinglish_message("30/11 ko 2565 bill", current_time_str=ref.isoformat())[0]
    assert res["amount"] == 2565
    assert datetime.fromisoformat(res["date"]).date() == datetime(2026, 11, 30).date()

    res = parse_hinglish_message("30-11-2025 ko 1130 bill", current_time_str=ref.isoformat())[0]
    assert res["amount"] == 1130
    assert datetime.fromisoformat(res["date"]).date() == datetime(2025, 11, 30).date()

    res = parse_hinglish_message("2025-11-29 ko 1130 bill", current_time_str=ref.isoformat())[0]
    assert res["amount"] == 1130
    assert datetime.fromisoformat(res["date"]).date() == datetime(2025, 11, 29).date()

def test_month_date_does_not_swallow_large_amount():
    # 2565 valid saal nahi hai, isliye wo amount hi rahega.
    ref = datetime(2026, 12, 2, 10, 0, tzinfo=KOLKATA_TZ)
    res = parse_hinglish_message("30 november 2565 bill", current_time_str=ref.isoformat())[0]
    assert res["amount"] == 2565
    assert datetime.fromisoformat(res["date"]).date() == datetime(2026, 11, 30).date()

def test_two_digit_year_uses_correct_century():
    # "'99" 2099 nahi, 1999 hona chahiye.
    ref = datetime(2026, 12, 2, 10, 0, tzinfo=KOLKATA_TZ)
    res = parse_hinglish_message("30/11/99 ko 1130 bill", current_time_str=ref.isoformat())[0]
    assert res["amount"] == 1130
    assert datetime.fromisoformat(res["date"]).date() == datetime(1999, 11, 30).date()

    # Recent saal 2000s me hi rahe: "30/11/25" -> 2025.
    res = parse_hinglish_message("30/11/25 ko 1130 bill", current_time_str=ref.isoformat())[0]
    assert res["amount"] == 1130
    assert datetime.fromisoformat(res["date"]).date() == datetime(2025, 11, 30).date()

def test_explicit_date_with_comma_year():
    # "november 30, 2025" comma ki wajah se do transactions me na toote.
    ref = datetime(2026, 12, 2, 10, 0, tzinfo=KOLKATA_TZ)
    res = parse_hinglish_message("november 30, 2025 ko 500 bill", current_time_str=ref.isoformat())
    assert len(res) == 1
    assert res[0]["amount"] == 500
    assert datetime.fromisoformat(res[0]["date"]).date() == datetime(2025, 11, 30).date()
def test_slashed_non_dates_are_not_date_numbers():
    # "50-50" split hai, date nahi.
    assert explicit_date_numbers("Dinner 1200 hum 50-50 share kiya") == set()
    # "1/2 kilogram" quantity hai, date nahi (kilo/kilogram dono).
    assert explicit_date_numbers("1/2 kilogram aata 50") == set()
    assert explicit_date_numbers("1/2 kg aata 50") == set()
    # "1/3rd share" bhi date nahi.
    assert explicit_date_numbers("1/3rd share 300") == set()
    # Asli dates abhi bhi pakdi jati hain.
    assert 30 in explicit_date_numbers("30/11 ko 2565 bill")
    assert 2025 in explicit_date_numbers("30/11/2025 ko 1130 bill")
    assert 30 in explicit_date_numbers("30 november 2025 ko 2565 bill")


def test_collapse_amount_sums_only_with_currency():
    assert collapse_amount_sums("300 + 350 rs") == "650 rs"
    assert collapse_amount_sums("300 + 350 rupees wapis mile") == "650 rupees wapis mile"
    # Currency ke bina plus separator hi hai (do alag transactions).
    assert collapse_amount_sums("100 chai + 200 petrol") == "100 chai + 200 petrol"


def test_amount_sum_is_one_transaction():
    """'300 + 350 rs' do entries nahi, ek 650 ki entry hai."""
    ref = datetime(2026, 12, 7, 19, 0, tzinfo=KOLKATA_TZ).isoformat()
    txs = parse_hinglish_message("Mummy se recharge ke 300 + 350 rs wapis mile", ref)

    assert len(txs) == 1
    assert txs[0]["amount"] == 650
    assert txs[0]["intent"] == "income"
    assert txs[0]["person"] == "Mummy"


def test_plus_without_currency_still_splits():
    txs = parse_hinglish_message("100 chai + 200 petrol")

    assert [t["amount"] for t in txs] == [100, 200]
    assert all(t["intent"] == "expense" for t in txs)


def test_money_back_phrase_is_income():
    ref = datetime(2026, 12, 7, 19, 0, tzinfo=KOLKATA_TZ).isoformat()
    txs = parse_hinglish_message("300 + 350 rs wapis mile", ref)

    assert len(txs) == 1
    assert txs[0]["amount"] == 650
    assert txs[0]["intent"] == "income"
