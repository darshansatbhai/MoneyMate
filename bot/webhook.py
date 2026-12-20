"""
bot/webhook.py — Production ka entry point. Render isi file ko chalata hai
(Dockerfile ka CMD aur bot/Procfile dekho).

Do routes hain:
  POST /telegram — Telegram ka update aata hai (secret token check hota hai).
  GET  /health   — deploy ka commit, database status aur polling ki haalat.

WEBHOOK_URL set na ho to bot apna polling loop khud chalata hai (neeche
_poll_loop). Ye loop kabhi chupchaap band nahi hota: koi bhi error aane par
3 second ruk kar phir se try karta hai, aur /health me "polling" status
dikhta hai (running, last_poll, updates, error).
"""

import asyncio
import logging
import os
import time
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request, Response
from telegram import Update
from telegram.error import Conflict, TelegramError

from bot import get_application
from db import storage_status, supabase_host
from greetings import send_due_greetings

logging.basicConfig(format='%(asctime)s - %(name)s - %(levelname)s - %(message)s', level=logging.INFO)
logger = logging.getLogger(__name__)

application = None
_poll_task = None

# /health me dikhne wali live haalat
_polling_state = {
    "running": False,
    "last_poll": None,   # epoch seconds (last successful getUpdates)
    "updates": 0,        # is boot me kitne updates aaye
    "error": None,       # aakhri error (agar koi ho)
}


async def _poll_loop(app):
    """Apna polling loop — rukta nahi, error par retry karta hai."""
    _polling_state["running"] = True
    offset = None
    try:
        await app.bot.delete_webhook(drop_pending_updates=False)
    except (TelegramError, Exception) as exc:
        logger.warning("delete_webhook failed at start: %s", exc)

    while True:
        try:
            updates = await app.bot.get_updates(
                offset=offset,
                timeout=10,
                allowed_updates=Update.ALL_TYPES,
            )
            _polling_state["last_poll"] = time.time()
            _polling_state["error"] = None
            for update in updates:
                offset = update.update_id + 1
                _polling_state["updates"] += 1
                try:
                    await app.process_update(update)
                except Exception:
                    logger.exception("Handler failed for update %s", update.update_id)
        except asyncio.CancelledError:
            _polling_state["running"] = False
            raise
        except Conflict as exc:
            # Koi doosra poller isi bot ko messages de raha hai. Thoda ruk kar
            # phir try karo; 409 par loop band nahi hona chahiye.
            _polling_state["error"] = "Conflict: " + str(exc)[:200]
            logger.error("Polling conflict (doosra instance chal raha hai?): %s", exc)
            await asyncio.sleep(5)
        except Exception as exc:
            _polling_state["error"] = type(exc).__name__ + ": " + str(exc)[:200]
            logger.exception("Polling error; 3s baad retry")
            await asyncio.sleep(3)


@asynccontextmanager
async def lifespan(app: FastAPI):
    global application, _poll_task
    application = get_application()
    if not application:
        logger.error("Failed to initialize Telegram application.")
        yield
        return

    await application.initialize()
    await application.start()

    webhook_url = os.getenv("WEBHOOK_URL")
    secret_token = os.getenv("WEBHOOK_SECRET", "super_secret_token_123")

    if webhook_url:
        await application.bot.set_webhook(url=webhook_url, secret_token=secret_token)
        logger.info(f"Webhook set to {webhook_url}")
        _polling_state["running"] = False
    else:
        logger.info("WEBHOOK_URL not set! Polling loop shuru (self-healing).")
        _poll_task = asyncio.create_task(_poll_loop(application))

    yield

    if _poll_task and not _poll_task.done():
        _poll_task.cancel()
        try:
            await _poll_task
        except (asyncio.CancelledError, Exception):
            pass
    if application:
        await application.stop()
        await application.shutdown()


app = FastAPI(lifespan=lifespan)

@app.post("/telegram")
async def telegram_webhook(request: Request):
    secret_token = request.headers.get("X-Telegram-Bot-Api-Secret-Token")
    expected_secret = os.getenv("WEBHOOK_SECRET", "super_secret_token_123")

    if secret_token != expected_secret:
        return Response(status_code=403, content="Forbidden")

    data = await request.json()
    update = Update.de_json(data, application.bot)

    await application.process_update(update)
    return Response(status_code=200, content="OK")

@app.post("/greet")
async def send_greetings(request: Request):
    """GitHub Actions cron isse har 30 min me hit karta hai (secret header ke saath)."""
    expected = os.getenv("GREET_SECRET") or os.getenv("WEBHOOK_SECRET") or ""
    provided = request.headers.get("X-Greet-Secret", "")
    if not expected or provided != expected:
        return Response(status_code=403, content="Forbidden")
    if application is None:
        return Response(status_code=503, content="Bot not ready")
    return await send_due_greetings(application.bot)


@app.get("/health")
async def health_check():
    last = _polling_state["last_poll"]
    bot_username = None
    if application is not None:
        try:
            bot_username = application.bot.username
        except Exception:
            bot_username = None
    return {
        "status": "ok",
        "message": "MoneyMate Bot is running",
        "commit": os.getenv("RENDER_GIT_COMMIT", "local")[:7],
        "db": storage_status(),
        "db_host": supabase_host(),
        "bot": bot_username,
        "polling": {
            "running": _polling_state["running"],
            "last_poll_sec_ago": round(time.time() - last, 1) if last else None,
            "updates": _polling_state["updates"],
            "error": _polling_state["error"],
        },
    }
