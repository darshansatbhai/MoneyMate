"""
bot/scripts/get_token.py — Supabase se kisi user ka dashboard_token print karta hai.

Dashboard ka link /d/<token> hota hai, aur token hi password hai. Testing ke
waqt ye jaanne ke liye ki kaunsa link kholna hai, ye script chalao.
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
        "(copy bot/.env.example to bot/.env). Never hardcode the service key."
    )

supabase = create_client(SUPABASE_URL, SUPABASE_SERVICE_KEY)
res = supabase.table("users").select("dashboard_token").limit(1).execute()
if res.data:
    print(res.data[0]["dashboard_token"])
else:
    print("No users found.")
