"""
bot/webhook.py — Production ka entry point. Render isi file ko chalata hai
(Dockerfile ka CMD aur bot/Procfile dekho).

Do routes hain:
  POST /telegram — Telegram ka update aata hai (secret token check hota hai).
  GET  /health   — deploy ka commit + database status (Supabase ya fallback).

WEBHOOK_URL set na ho to bot khud polling mode me chal jata hai, isliye bina
webhook ke bhi Render par kaam karta hai.
"""

import logging
import os
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request, Response
from telegram import Update

from bot import get_application
from db import storage_status, supabase_host
from greetings import send_due_greetings

logging.basicConfig(format='%(asctime)s - %(name)s - %(levelname)s - %(message)s', level=logging.INFO)
logger = logging.getLogger(__name__)

application = None

@asynccontextmanager
async def lifespan(app: FastAPI):
    global application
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
    else:
        logger.info("WEBHOOK_URL not set! Running in background polling mode with active HTTP health check...")
        await application.bot.delete_webhook(drop_pending_updates=False)
        await application.updater.start_polling()
        
    yield
    
    if application:
        if application.updater and application.updater.running:
            await application.updater.stop()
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
    return {"status": "ok", "message": "MoneyMate Bot is running", "commit": os.getenv("RENDER_GIT_COMMIT", "local")[:7], "db": storage_status(), "db_host": supabase_host()}
