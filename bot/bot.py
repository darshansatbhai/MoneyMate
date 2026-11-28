"""
MoneyMate bot ka poora Telegram side - handlers, keyboards aur replies.

Ek message ka safar:
    1. rate limit check        -> 20 messages/minute se zyada ho to rok dete hain
    2. parser.parse_expense_text -> Gemini text ko transactions me todta hai
    3. db.save_transaction     -> Supabase me rows
    4. reply                   -> summary + dashboard link

Do tarah se chalta hai, handlers same rehte hain:
    - locally           : python bot.py        (polling)
    - production (Render): webhook.py -> uvicorn (webhook)

Text Hinglish me hai kyunki target user wahi hai, par variable/function names
English me rakhe hain taaki code padhna aasan rahe.
"""

import asyncio
import logging
import os
from datetime import datetime

from dotenv import load_dotenv
from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.ext import (
    Application,
    CallbackQueryHandler,
    CommandHandler,
    ContextTypes,
    ConversationHandler,
    MessageHandler,
    filters,
)

from db import save_transaction, supabase, upsert_user
from parser import parse_expense_text

load_dotenv()

logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s", level=logging.INFO
)
logger = logging.getLogger(__name__)

# ConversationHandler ka state - button dabane ke baad user ka agla text
# isi state me handle hota hai.
WAITING_FOR_INPUT = 1

# Rate limit: {telegram_id: [timestamp, timestamp, ...]}
# In-memory hai, isliye server restart pe reset ho jaata hai aur multiple
# instances me shared nahi hota. Ek instance ke liye kaafi hai; scale karna
# ho to Redis pe shift karna padega.
user_message_times: dict[int, list[float]] = {}
RATE_LIMIT_MESSAGES = 20
RATE_LIMIT_WINDOW_SECONDS = 60

# Telegram ka message limit ~1 min hai; duplicate save rokne ke liye
DEFAULT_DASHBOARD_URL = "https://moneymate-website.vercel.app"


def check_rate_limit(user_id: int) -> bool:
    """True = message process karo, False = user bahut fast bhej raha hai."""
    now = datetime.now().timestamp()
    stamps = user_message_times.setdefault(user_id, [])

    # Window se purane timestamps hata do, phir count karo
    stamps[:] = [stamp for stamp in stamps if now - stamp < RATE_LIMIT_WINDOW_SECONDS]

    if len(stamps) >= RATE_LIMIT_MESSAGES:
        return False

    stamps.append(now)
    return True


def get_main_menu_keyboard() -> InlineKeyboardMarkup:
    keyboard = [
        [
            InlineKeyboardButton("Add Expense", callback_data="add_expense"),
            InlineKeyboardButton("Add Income", callback_data="add_income"),
        ],
        [
            InlineKeyboardButton("Split", callback_data="split"),
            InlineKeyboardButton("Who Owes", callback_data="who_owes"),
        ],
        [
            InlineKeyboardButton("Monthly Report", callback_data="report"),
            InlineKeyboardButton("Undo", callback_data="undo"),
        ],
    ]
    return InlineKeyboardMarkup(keyboard)


def get_post_action_keyboard() -> InlineKeyboardMarkup:
    # Save ke baad sirf wahi do cheezein dikhate hain jo user turant karna
    # chahta hai - poora menu bhejna spam lagta hai.
    keyboard = [
        [
            InlineKeyboardButton("Undo", callback_data="undo"),
            InlineKeyboardButton("Monthly Report", callback_data="report"),
        ]
    ]
    return InlineKeyboardMarkup(keyboard)


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    user = update.effective_user
    # User ko yahin register kar dete hain, taaki pehle message pe hi
    # dashboard token ban jaaye.
    upsert_user(user.id, user.full_name)

    welcome_msg = (
        f"Namaste {user.mention_html()}! 🙏\n\n"
        f"Main <b>MoneyMate</b> hoon - aapka apna personal AI finance manager. 💼\n\n"
        f"Sirf mujhe text kijiye (e.g. '20 ki water bottle') aur main auto-save kar dunga!"
    )
    await update.message.reply_html(welcome_msg, reply_markup=get_main_menu_keyboard())
    return ConversationHandler.END


async def menu(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    await update.message.reply_text("Main Menu:", reply_markup=get_main_menu_keyboard())
    return ConversationHandler.END


async def button_handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """
    Inline buttons ka switch. Har branch do me se ek karti hai:
    - seedha jawab de ke END kar deti hai (report/undo/who_owes)
    - user se text maang ke WAITING_FOR_INPUT me le jaati hai
    """
    query = update.callback_query
    await query.answer()  # warna Telegram pe button loading pe atka rehta hai

    data = query.data
    user = update.effective_user

    if data == "add_expense":
        await query.edit_message_text("Kitne ka aur kya kharcha hua? (e.g. '500 dinner')")
        context.user_data["action"] = "expense"
        return WAITING_FOR_INPUT

    if data == "add_income":
        await query.edit_message_text("Kahan se paise aaye? (e.g. 'Salary 50000')")
        context.user_data["action"] = "income"
        return WAITING_FOR_INPUT

    if data == "split":
        await query.edit_message_text(
            "Kiske sath split karna hai? (e.g. 'Rahul ko 500 diye movie ke')"
        )
        context.user_data["action"] = "split"
        return WAITING_FOR_INPUT

    if data == "who_owes":
        await query.edit_message_text(await calculate_owed(user.id))
        return ConversationHandler.END

    if data == "report":
        await send_report(query.message, user.id, user.full_name)
        return ConversationHandler.END

    if data == "undo":
        await query.edit_message_text(await perform_undo(user.id))
        return ConversationHandler.END

    return ConversationHandler.END


async def calculate_owed(telegram_id: int) -> str:
    """
    Udhaar ka hisaab - person wise balance nikaal ke text banata hai.

    Sign convention (dashboard bhi yahi follow karta hai):
        +  = usne aapko dena hai (lent, settle_paid)
        -  = aapko usne dena hai (borrowed, settle_received)
    """
    if not supabase:
        return "Database not configured."

    db_user = upsert_user(telegram_id, "User")
    if not db_user:
        return "User not found."

    rows = (
        supabase.table("transactions")
        .select("*")
        .eq("user_id", db_user["id"])
        .is_("deleted_at", "null")  # soft delete hue entries count nahi hoti
        .execute()
        .data
    )

    balances: dict[str, float] = {}
    for tx in rows:
        person = tx.get("person")
        if not person:
            continue

        # "rahul" aur "Rahul" alag na dikhein, isliye name title case me
        person = person.title()
        balances.setdefault(person, 0)

        amount = tx["amount"]
        intent = tx["transaction_type"]

        if intent == "lent":
            balances[person] += amount
        elif intent == "settle_received":
            balances[person] -= amount
        elif intent == "borrowed":
            balances[person] -= amount
        elif intent == "settle_paid":
            balances[person] += amount

    lines = []
    for person, balance in balances.items():
        # 0.01 se chhota farak rounding ka hai, usko ignore karte hain
        if abs(balance) <= 0.01:
            continue
        if balance > 0:
            lines.append(f"{person} owes you ₹{balance:.2f}")
        else:
            lines.append(f"You owe {person} ₹{abs(balance):.2f}")

    if not lines:
        return "You are all settled up! 🎉"

    return "🤝 <b>Pending Udhaar:</b>\n" + "\n".join(lines)


async def owed_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_html(await calculate_owed(update.effective_user.id))


async def perform_undo(telegram_id: int) -> str:
    """
    Sabse latest transaction hata deta hai.

    Abhi hard delete hai (row chali jaati hai). Schema me deleted_at column hai,
    to aage isko soft delete kar sakte hain - tab undo bhi undo ho sakega.
    """
    if not supabase:
        return "Database not configured."

    db_user = upsert_user(telegram_id, "User")
    if not db_user:
        return "User not found."

    latest = (
        supabase.table("transactions")
        .select("*")
        .eq("user_id", db_user["id"])
        .order("created_at", desc=True)
        .limit(1)
        .execute()
    )

    if not latest.data:
        return "Nothing to undo."

    supabase.table("transactions").delete().eq("id", latest.data[0]["id"]).execute()
    return "✅ Last transaction undone successfully!"


async def undo_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(await perform_undo(update.effective_user.id))


async def send_report(message_obj, telegram_id: int, name: str):
    """
    Mahine ka total + user ka private dashboard link.

    Link me token hai, isliye login ki zarurat nahi padti - jo link rakhta hai
    wahi data dekh sakta hai. Token hi password hai, isliye ise publicly
    share mat karna.
    """
    db_user = upsert_user(telegram_id, name)
    token = db_user.get("dashboard_token") if db_user else ""
    dashboard_url = os.getenv("DASHBOARD_BASE_URL", DEFAULT_DASHBOARD_URL).rstrip("/")

    # Dashboard ek hi route pe hai: Next app server pe /d/<token> render karta hai.
    full_url = f"{dashboard_url}/d/{token}" if token else dashboard_url

    total = 0.0
    if supabase and db_user:
        now = datetime.now()
        month_start = now.replace(
            day=1, hour=0, minute=0, second=0, microsecond=0
        ).isoformat()

        rows = (
            supabase.table("transactions")
            .select("amount")
            .eq("user_id", db_user["id"])
            .eq("transaction_type", "expense")
            .gte("created_at", month_start)
            .execute()
            .data
        )
        total = sum(tx["amount"] for tx in rows)

    await message_obj.reply_html(
        f"📊 <b>Monthly Summary</b>\n"
        f"Total Spent: ₹{total:.2f}\n\n"
        f"Full Dashboard:\n{full_url}"
    )


async def report_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await send_report(
        update.message, update.effective_user.id, update.effective_user.full_name
    )


async def handle_text(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """
    Har normal text message yahan aata hai - yahi bot ka main brain hai.

    Kuch khaas cases jo pehle handle karte hain:
    - "monthly report" type karne pe report (kyunki purane users ko button nahi mila tha)
    - rate limit
    - pichhli baar clarification maanga tha to purane text ke saath jod dete hain
    """
    user = update.effective_user
    text = update.message.text

    if text.lower() == "monthly report":
        await send_report(update.message, user.id, user.full_name)
        return ConversationHandler.END

    if not check_rate_limit(user.id):
        await update.message.reply_text(
            "You are sending messages too fast! Limit: 20 per minute."
        )
        return ConversationHandler.END

    # Clarification wala flow: pehla text adhoora tha, user ne jawab diya.
    # Dono ko jod ke dobara parse karte hain, warna context chala jaata hai.
    if context.user_data.get("needs_clarification") and context.user_data.get("pending_text"):
        text = context.user_data["pending_text"] + " . Clarification: " + text
        context.user_data["needs_clarification"] = False
        context.user_data["pending_text"] = None

    # Gemini call 1-3 second le sakti hai, isliye turant "Processing" bhej dete
    # hain warna user ko lagta hai bot ne reply nahi kiya.
    wait_msg = await update.message.reply_text("⏳ Processing...")

    try:
        current_time = datetime.now().isoformat()
        # SDK sync hai - thread me daalna zaroori hai, warna baaki updates
        # jab tak Gemini ka jawab nahi aata tab tak ruk jaate hain.
        parsed_list = await asyncio.to_thread(parse_expense_text, text, current_time)

        if not parsed_list:
            await wait_msg.edit_text("❌ No transactions found in your message.")
            return ConversationHandler.END

        # Agar ek bhi entry adhoori hai to kuch bhi save nahi karte,
        # pehle user se pooch lete hain. Aadha-adhoora save karna confusion
        # create karta tha.
        for parsed in parsed_list:
            if parsed.needs_clarification and parsed.question:
                context.user_data["needs_clarification"] = True
                context.user_data["pending_text"] = text
                await wait_msg.edit_text(f"🤔 {parsed.question}")
                return WAITING_FOR_INPUT

        db_user = upsert_user(user.id, user.full_name)
        if db_user:
            replies = []

            for parsed in parsed_list:
                tx_data = parsed.model_dump()
                tx_data["transaction_type"] = parsed.intent
                if parsed.person:
                    tx_data["person"] = parsed.person
                save_transaction(db_user["id"], tx_data)

                # Laal = paisa gaya, hara = paisa aaya/udhaar ka hisaab
                emoji = "🔴" if parsed.intent in ["expense", "lent", "settle_paid"] else "🟢"

                if parsed.date:
                    try:
                        dt_obj = datetime.fromisoformat(parsed.date.replace("Z", "+00:00"))
                        dt_str = dt_obj.strftime("%d %b, %Y")
                    except (ValueError, TypeError):
                        # AI kabhi kabhi date thodi alag format me deta hai,
                        # us case me aaj ki date dikha dete hain - entry save
                        # ho jaati hai, reply me sirf date galat hoti hai.
                        dt_str = datetime.now().strftime("%d %b, %I:%M %p")
                else:
                    dt_str = datetime.now().strftime("%d %b, %I:%M %p")

                label = parsed.note or parsed.intent.title()
                replies.append(f"{emoji} ₹{parsed.amount} · {parsed.category} · {label} for {dt_str}")

            reply_text = "\n".join(replies)
            if len(parsed_list) > 1:
                reply_text = f"✅ Saved {len(parsed_list)} entries:\n{reply_text}"

            await wait_msg.edit_text(reply_text, reply_markup=get_post_action_keyboard())

    except Exception as exc:
        # Poora traceback log me jaata hai (debugging ke liye), user ko
        # simple message dikhta hai.
        logger.error("Parsing/saving fail hui: %s", exc)
        await wait_msg.edit_text("❌ Sorry, I couldn't understand that. Could you rephrase?")

    return ConversationHandler.END


def get_application() -> Application | None:
    """
    Handlers register karke Telegram Application banata hai.

    ConversationHandler me entry_points, states aur fallbacks teeno me
    commands dobara likhe hain - Telegram aisa hi maangta hai: conversation
    ke beech me bhi /start ya /report kaam karna chahiye.
    """
    token = os.getenv("TELEGRAM_BOT_TOKEN")
    if not token:
        logger.error("TELEGRAM_BOT_TOKEN missing hai.")
        return None

    application = Application.builder().token(token).build()

    common_commands = [
        CommandHandler("start", start),
        CommandHandler("menu", menu),
        CommandHandler("owed", owed_command),
        CommandHandler("undo", undo_command),
        CommandHandler("report", report_command),
    ]

    conversation = ConversationHandler(
        entry_points=[
            *common_commands,
            CallbackQueryHandler(button_handler),
            MessageHandler(filters.TEXT & ~filters.COMMAND, handle_text),
        ],
        states={
            WAITING_FOR_INPUT: [
                MessageHandler(filters.TEXT & ~filters.COMMAND, handle_text)
            ]
        },
        fallbacks=[*common_commands, CallbackQueryHandler(button_handler)],
    )

    application.add_handler(conversation)
    return application


def main():
    # Local development ke liye polling (webhook ke liye public URL chahiye
    # hota hai, laptop pe woh nahi hota).
    app = get_application()
    if app:
        logger.info("Bot polling mode me start ho raha hai...")
        app.run_polling(allowed_updates=Update.ALL_TYPES)


if __name__ == "__main__":
    main()
