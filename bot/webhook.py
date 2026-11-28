"""
Production entry point - FastAPI server jo Telegram ka webhook sunta hai.

Telegram har message pe is server ke /telegram route ko POST karta hai.
Polling ke bajaye webhook isliye chuna kyunki Render ke free tier pe
background worker 24x7 nahi chalta, aur webhook sirf tab jagta hai jab
message aata hai.

Start karne ka tarika (Procfile dekho):
    uvicorn webhook:app --host 0.0.0.0 --port $PORT
"""

import logging
import os
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request, Response
from telegram import Update

from bot import get_application

logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s", level=logging.INFO
)
logger = logging.getLogger(__name__)

# Application object ko lifespan me banate hain aur route isi ko use karta hai.
# Module level pe isliye rakhna pada kyunki route function ko iski zarurat hoti
# hai - isse har request pe naya application banane se bach jaate hain.
application = None


@asynccontextmanager
async def lifespan(app: FastAPI):
    """
    Server start hote hi Telegram application ready karo, band hote waqt
    saaf-saaf shutdown karo.

    set_webhook yahin call hota hai, isliye har deploy ke baad webhook khud
    update ho jaata hai - manually setWebhook chalane ki zarurat nahi padti.
    """
    global application

    application = get_application()
    if not application:
        logger.error("Telegram application ban nahi paya - TELEGRAM_BOT_TOKEN check karo.")
        yield
        return

    await application.initialize()
    await application.start()

    webhook_url = os.getenv("WEBHOOK_URL")
    # NOTE: ye fallback secret sirf local testing ke liye hai. Render pe
    # WEBHOOK_SECRET env var set hai, isliye production me strong value use hoti hai.
    secret_token = os.getenv("WEBHOOK_SECRET", "super_secret_token_123")

    if webhook_url:
        await application.bot.set_webhook(url=webhook_url, secret_token=secret_token)
        logger.info("Webhook set: %s", webhook_url)
    else:
        logger.warning("WEBHOOK_URL set nahi hai - webhook configure nahi hua.")

    yield

    if application:
        await application.stop()
        await application.shutdown()


app = FastAPI(lifespan=lifespan)


@app.post("/telegram")
async def telegram_webhook(request: Request):
    """
    Telegram ka actual update yahan aata hai.

    Secret header check isliye zaroori hai kyunki URL public hai - bina check
    ke koi bhi fake update bhej ke database me entry daal sakta tha. Galat
    header pe 403.
    """
    received_secret = request.headers.get("X-Telegram-Bot-Api-Secret-Token")
    expected_secret = os.getenv("WEBHOOK_SECRET", "super_secret_token_123")

    if received_secret != expected_secret:
        return Response(status_code=403, content="Forbidden")

    data = await request.json()
    update = Update.de_json(data, application.bot)

    # process_update ke andar hi bot.py wale handlers chalte hain.
    await application.process_update(update)
    return Response(status_code=200, content="OK")


@app.get("/health")
async def health_check():
    # Render is route ko hit karke check karta hai ki service zinda hai.
    return {"status": "ok", "message": "MoneyMate Bot is running"}
