"""
bot/scripts/seed_dummy_data.py — Supabase me dummy transactions bharta hai (testing ke liye).

Statement, dashboard aur /report ka look check karne ke liye sample data chahiye
hota hai — ye script wahi banata hai. Asli user ka data mat chhedna; ye script
testing wale project par hi chalana.
"""

import os
import random
from datetime import datetime, timedelta, timezone
from dotenv import load_dotenv
from supabase import create_client

load_dotenv()

SUPABASE_URL = os.getenv("SUPABASE_URL")
SUPABASE_SERVICE_KEY = os.getenv("SUPABASE_SERVICE_KEY")

if not SUPABASE_URL or not SUPABASE_SERVICE_KEY:
    raise SystemExit(
        "SUPABASE_URL and SUPABASE_SERVICE_KEY must be set in the environment "
        "(copy .env.example to .env). Never hardcode the service key."
    )

supabase = create_client(SUPABASE_URL, SUPABASE_SERVICE_KEY)

res = supabase.table("users").select("id").limit(1).execute()
if not res.data:
    print("No user found.")
    exit(1)

user_id = res.data[0]['id']

dummy_txs = [
    {"type": "income", "amount": 50000, "category": "Salary", "note": "October Salary", "person": None},
    {"type": "expense", "amount": 800, "category": "Food", "note": "Dinner with friends", "person": None},
    {"type": "expense", "amount": 1200, "category": "Transport", "note": "Uber to office", "person": None},
    {"type": "expense", "amount": 150, "category": "Food", "note": "Coffee", "person": None},
    {"type": "lent", "amount": 500, "category": "Entertainment", "note": "Movie tickets", "person": "Rahul"},
    {"type": "expense", "amount": 4000, "category": "Shopping", "note": "New shoes", "person": None},
    {"type": "lent", "amount": 1000, "category": "Food", "note": "Lunch split", "person": "Amit"},
    {"type": "borrowed", "amount": 200, "category": "Transport", "note": "Cab fare", "person": "Sneha"},
    {"type": "expense", "amount": 2500, "category": "Bills", "note": "Electricity bill", "person": None},
    {"type": "settle_received", "amount": 500, "category": "Transfer", "note": "Rahul paid back for movie", "person": "Rahul"},
    {"type": "income", "amount": 2000, "category": "Freelance", "note": "Logo design project", "person": None},
    {"type": "expense", "amount": 300, "category": "Health", "note": "Medicines", "person": None},
]

now = datetime.now(timezone.utc)
count = 0
for tx in dummy_txs:
    note = tx.get("note", "")
    person = tx.get("person")
    desc = f"[{person}] {note}".strip() if person else note
    
    new_tx = {
        "user_id": user_id,
        "amount": tx["amount"],
        "currency": "INR",
        "category": tx["category"],
        "transaction_type": tx["type"],
        "description": desc
    }
    
    days_ago = random.randint(0, 6)
    hours_ago = random.randint(0, 23)
    minutes_ago = random.randint(0, 59)
    tx_time = now - timedelta(days=days_ago, hours=hours_ago, minutes=minutes_ago)
    new_tx['created_at'] = tx_time.isoformat()
    
    supabase.table("transactions").insert(new_tx).execute()
    count += 1

print(f"Successfully inserted {count} dummy transactions!")
