"""bot/greetings.py — Good morning/afternoon/evening/night messages.

Bot khud message bhejta hai (proactive), par sirf un users ko jinhone bot ko
kabhi /start kiya ho. Din me ek hi greeting per user jati hai — uske liye
`users.last_greeting` column use hota hai.

Scheduler app ke andar nahi hai (Render free instance idle me so jata hai).
GitHub Actions har 30 min me POST /greet karta hai, wo request service ko jaga
deta hai aur ye function chal jata hai.
"""

import logging
import random
from datetime import datetime

import db

logger = logging.getLogger(__name__)

# (naam, shuru hour, aakhir hour, messages) — IST, hour inclusive.
SLOT_WINDOWS = [
    (
        "morning",
        7,
        11,
        [
            "Good morning {name} ☀️ Chai ke saath aaj ka pehla kharcha likh dein?",
            "Subah bakhair {name} 🌤️ Aaj kya plan hai?",
            "Good morning {name}! Kal ka hisaab update kar liya? ☕",
        ],
    ),
    (
        "afternoon",
        12,
        16,
        [
            "Good afternoon {name} 🌞 Lunch ke baad hisaab update kar lein?",
            "Good afternoon {name}! Aaj ka kharcha yaad hai? 😄",
            "Dopahar ho gayi {name} 🍽️ Kuch likhna hai to bhej dena.",
        ],
    ),
    (
        "evening",
        17,
        20,
        [
            "Good evening {name} 🌆 Aaj ka kharcha likh dein?",
            "Shaam ho gayi {name} ✨ Din kaisa raha?",
            "Good evening {name}! /report se mahine ka hisaab dekh sakte ho 📊",
        ],
    ),
    (
        "night",
        21,
        23,
        [
            "Good night {name} 🌙 So jane se pehle aaj ka hisaab?",
            "Raat ho gayi {name} 😴 Aaj ka kharcha likh diya?",
            "Good night {name} 💤 Kal phir milte hain.",
        ],
    ),
]


def greeting_slot(now: datetime | None = None) -> str | None:
    """Ab kaun sa greeting slot hai; window ke bahar (raat 12-6) None."""
    hour = (now or db.get_now_ist()).hour
    for name, start, end, _ in SLOT_WINDOWS:
        if start <= hour <= end:
            return name
    return None


def build_greeting(name: str, slot: str, rng: random.Random | None = None) -> str:
    messages = next(m for n, _, _, m in SLOT_WINDOWS if n == slot)
    text = (rng or random).choice(messages)
    return text.format(name=(name or "").strip() or "dost")


def _as_date(value) -> str:
    return str(value)[:10] if value else ""


async def send_due_greetings(bot, now: datetime | None = None) -> dict:
    """Ek slot ke saare due greetings bhejo. Har user ka error alag handle hota hai."""
    now = now or db.get_now_ist()
    slot = greeting_slot(now)
    result = {"slot": slot, "sent": 0, "skipped": 0, "failed": 0, "total": 0}

    if not slot:
        result["reason"] = "outside_windows"
        return result

    users = db.get_greeting_users()
    result["total"] = len(users)
    today = now.date().isoformat()

    for user in users:
        telegram_id = user.get("telegram_id")
        if not user.get("greetings_enabled", True):
            result["skipped"] += 1
            continue
        if _as_date(user.get("last_greeting")) == today:
            result["skipped"] += 1
            continue
        if not telegram_id:
            result["skipped"] += 1
            continue

        try:
            await bot.send_message(
                chat_id=telegram_id,
                text=build_greeting(user.get("name") or "", slot),
            )
            db.mark_greeted(user.get("id"), today)
            result["sent"] += 1
        except Exception as e:
            # User ne bot block kiya ho sakta hai — baaki users ke liye rukna nahi.
            result["failed"] += 1
            logger.warning("Greeting fail hui (user %s): %s", telegram_id, e)

    return result
