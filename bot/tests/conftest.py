"""bot/tests/conftest.py — Tests ke liye safe defaults.

Tests kabhi live Telegram/Gemini/Supabase ko call nahi karte (client/db objects
mock hote hain). Phir bhi kuch modules import hote waqt env padhte hain, isliye
yahan dummy values set ki jati hain — CI me koi asli secret nahi chahiye.
"""

import os
import sys
from pathlib import Path

BOT_DIR = Path(__file__).resolve().parent.parent
if str(BOT_DIR) not in sys.path:
    sys.path.insert(0, str(BOT_DIR))

# Asli keys kabhi is file me na daalo — ye dummy values hain.
os.environ.setdefault("TELEGRAM_BOT_TOKEN", "123456:dummy-test-token")
os.environ.setdefault("GEMINI_API_KEY", "dummy-gemini-key")
os.environ.setdefault("SUPABASE_URL", "https://dummy.supabase.co")
os.environ.setdefault("SUPABASE_SERVICE_KEY", "dummy-service-key")
os.environ.setdefault("WEBHOOK_SECRET", "test-webhook-secret")
