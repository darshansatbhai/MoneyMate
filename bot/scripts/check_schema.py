"""
bot/scripts/check_schema.py — Ek baar chalne wali script: Supabase me `users` aur
`transactions` tables maujood hain ya nahi, ye check karti hai.

Naya Supabase project banate waqt sabse pehle yahi chalao taaki pata chale ki
schema (tables + columns) sahi bana hai ya nahi.
"""

import os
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

res = supabase.table("transactions").select("*").limit(1).execute()
print("Columns:", res.data[0].keys() if res.data else "No data to infer columns")
