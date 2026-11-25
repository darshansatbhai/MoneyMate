import os
import logging
import asyncio
from datetime import datetime
from dotenv import load_dotenv
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import (
    Application, CommandHandler, MessageHandler, CallbackQueryHandler,
    filters, ContextTypes, ConversationHandler
)

from db import upsert_user, save_transaction, supabase
from parser import parse_expense_text, ParsedTransaction

load_dotenv()

logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s", level=logging.INFO
)
logger = logging.getLogger(__name__)

# States for conversation
WAITING_FOR_INPUT = 1

# Simple rate limiter (in-memory)
user_message_times = {}

def check_rate_limit(user_id: int) -> bool:
    now = datetime.now().timestamp()
    if user_id not in user_message_times:
        user_message_times[user_id] = []
    
    # Keep only timestamps from the last 60 seconds
    user_message_times[user_id] = [t for t in user_message_times[user_id] if now - t < 60]
    
    if len(user_message_times[user_id]) >= 20:
        return False
        
    user_message_times[user_id].append(now)
    return True

def get_main_menu_keyboard():
    keyboard = [
        [
            InlineKeyboardButton("Add Expense", callback_data="add_expense"),
            InlineKeyboardButton("Add Income", callback_data="add_income")
        ],
        [
            InlineKeyboardButton("Split", callback_data="split"),
            InlineKeyboardButton("Who Owes", callback_data="who_owes")
        ],
        [
            InlineKeyboardButton("Monthly Report", callback_data="report"),
            InlineKeyboardButton("Undo", callback_data="undo")
        ]
    ]
    return InlineKeyboardMarkup(keyboard)

def get_post_action_keyboard():
    keyboard = [
        [
            InlineKeyboardButton("Undo", callback_data="undo"),
            InlineKeyboardButton("Monthly Report", callback_data="report")
        ]
    ]
    return InlineKeyboardMarkup(keyboard)

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    user = update.effective_user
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
    query = update.callback_query
    await query.answer()
    data = query.data
    user = update.effective_user
    
    if data == "add_expense":
        await query.edit_message_text("Kitne ka aur kya kharcha hua? (e.g. '500 dinner')")
        context.user_data['action'] = 'expense'
        return WAITING_FOR_INPUT
    elif data == "add_income":
        await query.edit_message_text("Kahan se paise aaye? (e.g. 'Salary 50000')")
        context.user_data['action'] = 'income'
        return WAITING_FOR_INPUT
    elif data == "split":
        await query.edit_message_text("Kiske sath split karna hai? (e.g. 'Rahul ko 500 diye movie ke')")
        context.user_data['action'] = 'split'
        return WAITING_FOR_INPUT
    elif data == "who_owes":
        await query.edit_message_text(await calculate_owed(user.id))
        return ConversationHandler.END
    elif data == "report":
        await send_report(query.message, user.id, user.full_name)
        return ConversationHandler.END
    elif data == "undo":
        msg = await perform_undo(user.id)
        await query.edit_message_text(msg)
        return ConversationHandler.END

    return ConversationHandler.END

async def calculate_owed(telegram_id: int) -> str:
    if not supabase:
        return "Database not configured."
    
    db_user = upsert_user(telegram_id, "User")
    if not db_user:
        return "User not found."
    
    user_id = db_user['id']
    
    # fetch all active udhaar transactions
    res = supabase.table("transactions").select("*").eq("user_id", user_id).is_("deleted_at", "null").execute()
    txs = res.data
    
    balances = {}
    for tx in txs:
        person = tx.get("person")
        if not person:
            continue
            
        person = person.title()
        if person not in balances:
            balances[person] = 0
            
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
    for person, bal in balances.items():
        if abs(bal) > 0.01:
            if bal > 0:
                lines.append(f"{person} owes you ₹{bal:.2f}")
            else:
                lines.append(f"You owe {person} ₹{abs(bal):.2f}")
                
    if not lines:
        return "You are all settled up! 🎉"
    return "🤝 <b>Pending Udhaar:</b>\n" + "\n".join(lines)

async def owed_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    msg = await calculate_owed(update.effective_user.id)
    await update.message.reply_html(msg)

async def perform_undo(telegram_id: int) -> str:
    if not supabase:
        return "Database not configured."
    
    db_user = upsert_user(telegram_id, "User")
    if not db_user:
        return "User not found."
        
    user_id = db_user['id']
    
    # get latest
    res = supabase.table("transactions").select("*").eq("user_id", user_id).order("created_at", desc=True).limit(1).execute()
    if not res.data:
        return "Nothing to undo."
        
    tx_id = res.data[0]['id']
    
    # hard delete
    supabase.table("transactions").delete().eq("id", tx_id).execute()
    
    return "✅ Last transaction undone successfully!"

async def undo_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    msg = await perform_undo(update.effective_user.id)
    await update.message.reply_text(msg)

async def send_report(message_obj, telegram_id, name):
    db_user = upsert_user(telegram_id, name)
    token = db_user.get("dashboard_token") if db_user else ""
    dashboard_url = os.getenv("DASHBOARD_BASE_URL", "https://moneymate-website.vercel.app").rstrip("/")
    # One dashboard route only: the Next app renders /d/<token> on the server.
    full_url = f"{dashboard_url}/d/{token}" if token else dashboard_url
    
    # calculate month total
    total = 0
    if supabase and db_user:
        now = datetime.now()
        start_of_month = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0).isoformat()
        res = supabase.table("transactions").select("amount").eq("user_id", db_user['id']).eq("transaction_type", "expense").gte("created_at", start_of_month).execute()
        total = sum(tx['amount'] for tx in res.data)
        
    await message_obj.reply_html(
        f"📊 <b>Monthly Summary</b>\n"
        f"Total Spent: ₹{total:.2f}\n\n"
        f"Full Dashboard:\n{full_url}"
    )

async def report_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await send_report(update.message, update.effective_user.id, update.effective_user.full_name)

async def handle_text(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    user = update.effective_user
    text = update.message.text
    
    if text.lower() == "monthly report":
        await send_report(update.message, user.id, user.full_name)
        return ConversationHandler.END
        
    if not check_rate_limit(user.id):
        await update.message.reply_text("You are sending messages too fast! Limit: 20 per minute.")
        return ConversationHandler.END

    if context.user_data.get('needs_clarification') and context.user_data.get('pending_text'):
        # append the clarification to the original text
        text = context.user_data['pending_text'] + " . Clarification: " + text
        context.user_data['needs_clarification'] = False
        context.user_data['pending_text'] = None

    wait_msg = await update.message.reply_text("⏳ Processing...")
    
    try:
        current_time = datetime.now().isoformat()
        parsed_list = await asyncio.to_thread(parse_expense_text, text, current_time)
        
        if not parsed_list:
            await wait_msg.edit_text("❌ No transactions found in your message.")
            return ConversationHandler.END
            
        for parsed in parsed_list:
            if parsed.needs_clarification and parsed.question:
                context.user_data['needs_clarification'] = True
                context.user_data['pending_text'] = text
                await wait_msg.edit_text(f"🤔 {parsed.question}")
                return WAITING_FOR_INPUT
            
        db_user = upsert_user(user.id, user.full_name)
        if db_user:
            replies = []
            for parsed in parsed_list:
                tx_data = parsed.model_dump()
                tx_data['transaction_type'] = parsed.intent
                if parsed.person:
                    tx_data['person'] = parsed.person
                save_transaction(db_user['id'], tx_data)
                
                emoji = "🔴" if parsed.intent in ["expense", "lent", "settle_paid"] else "🟢"
                
                if parsed.date:
                    try:
                        dt_obj = datetime.fromisoformat(parsed.date.replace("Z", "+00:00"))
                        dt_str = dt_obj.strftime("%d %b, %Y")
                    except Exception:
                        dt_str = datetime.now().strftime("%d %b, %I:%M %p")
                else:
                    dt_str = datetime.now().strftime("%d %b, %I:%M %p")
                    
                replies.append(f"{emoji} ₹{parsed.amount} · {parsed.category} · {parsed.note or parsed.intent.title()} for {dt_str}")
            
            reply_text = "\n".join(replies)
            if len(parsed_list) > 1:
                await wait_msg.edit_text(f"✅ Saved {len(parsed_list)} entries:\n{reply_text}", reply_markup=get_post_action_keyboard())
            else:
                await wait_msg.edit_text(reply_text, reply_markup=get_post_action_keyboard())

        
    except Exception as e:
        logger.error(f"Error parsing: {e}")
        await wait_msg.edit_text("❌ Sorry, I couldn't understand that. Could you rephrase?")
        
    return ConversationHandler.END

def get_application():
    token = os.getenv("TELEGRAM_BOT_TOKEN")
    if not token:
        logger.error("TELEGRAM_BOT_TOKEN not found.")
        return None

    application = Application.builder().token(token).build()

    conv_handler = ConversationHandler(
        entry_points=[
            CommandHandler("start", start),
            CommandHandler("menu", menu),
            CommandHandler("owed", owed_command),
            CommandHandler("undo", undo_command),
            CommandHandler("report", report_command),
            CallbackQueryHandler(button_handler),
            MessageHandler(filters.TEXT & ~filters.COMMAND, handle_text)
        ],
        states={
            WAITING_FOR_INPUT: [
                MessageHandler(filters.TEXT & ~filters.COMMAND, handle_text)
            ]
        },
        fallbacks=[
            CommandHandler("start", start),
            CommandHandler("menu", menu),
            CommandHandler("owed", owed_command),
            CommandHandler("undo", undo_command),
            CommandHandler("report", report_command),
            CallbackQueryHandler(button_handler)
        ]
    )

    application.add_handler(conv_handler)
    return application

def main():
    app = get_application()
    if app:
        logger.info("Starting bot in polling mode...")
        app.run_polling(allowed_updates=Update.ALL_TYPES)

if __name__ == "__main__":
    main()
