# bot/ — Telegram + AI backend

Ye folder poora backend hai: Telegram se message lena, Gemini se parse karna,
Supabase me save karna.

## Files (padhne ka order)

| File | Kaam |
|---|---|
| `webhook.py` | Production entry point. FastAPI + `uvicorn`, Telegram ka `/telegram` webhook aur `/health`. Render isi ko chalata hai (`Procfile`). |
| `bot.py` | Saare Telegram handlers — commands, inline buttons, rate limit, monthly report. Local pe `python bot.py` (polling) bhi isi se chalta hai. |
| `parser.py` | AI part. Hinglish text → `ParsedTransaction` list (Gemini 2.5 Flash + Pydantic schema). |
| `db.py` | Supabase helpers: `upsert_user`, `save_transaction`. Baaki code DB ko direct touch nahi karta. |
| `tests/` | Parser ke Hinglish cases (`pytest`). |
| `scripts/` | Ek-baar chalne wale helper scripts — schema check, dummy data seed, dashboard token nikalna. |

Data flow:

```
Telegram → webhook.py → bot.py (handlers) → parser.py → db.py → Supabase
                                                     ↘ dashboard (/d/<token>)
```

## Local setup

```bash
pip install -r requirements.txt
cp .env.example .env      # TELEGRAM_BOT_TOKEN, GEMINI_API_KEY, SUPABASE_URL,
                          # SUPABASE_SERVICE_KEY, DASHBOARD_BASE_URL
python bot.py             # polling mode (webhook ke bina)
```

Webhook mode (jaisa Render pe chalta hai):

```bash
uvicorn webhook:app --host 0.0.0.0 --port 8000
```

## Dhyan rakhne wali baatein

- Rate limit in-memory hai (20 messages/minute per user) — server restart pe reset.
- `WEBHOOK_SECRET` production me set hona chahiye, warna code ka default use hota hai.
- Service key sirf yahan aur `dashboard/src/lib/supabaseServer.ts` me hai; kahin aur use mat karo.
