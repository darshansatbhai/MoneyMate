"""
bot/bot.py — Telegram bot ke saare handlers (bot ka dimaag yahin hai).

Flow: message aata hai -> parser se samajh me aata hai -> db me save hota hai
-> reply aur inline keyboard banti hai.
Commands: /start, /menu, /report, /statement, /owed, /undo.

Local pe `python bot.py` chalao to polling mode me chalta hai. Production me
webhook.py isi file ka get_application() use karta hai, isliye dono jagah
same handlers chalte hain.
"""

import asyncio
import html
import io
import logging
import os
import re
from datetime import datetime

from dotenv import load_dotenv
from telegram import InlineKeyboardButton, InlineKeyboardMarkup, ReactionTypeEmoji, Update
from telegram.ext import (
    Application,
    CallbackQueryHandler,
    CommandHandler,
    ContextTypes,
    ConversationHandler,
    MessageHandler,
    filters,
)

from db import (
    KOLKATA_TZ,
    get_active_udhaar_transactions,
    get_group_summary,
    get_month_expense_summary,
    get_now_ist,
    get_recent_transactions,
    read_error_warning,
    save_transaction,
    set_greetings_enabled,
    soft_delete_latest_transaction,
    soft_delete_transaction,
    storage_warning,
    upsert_user,
)
from hinglish_engine import collapse_amount_sums
from parser import generate_chat_reply, parse_expense_text
from statement_service import generate_statement_image_for_user
from trip import format_trip_summary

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
            InlineKeyboardButton("📜 Statement", callback_data="stmt_menu")
        ],
        [
            InlineKeyboardButton("Undo", callback_data="undo")
        ]
    ]
    return InlineKeyboardMarkup(keyboard)

def get_post_action_keyboard():
    # Teen lambe buttons ek hi row me Telegram me cut ho rahe the ("Monthly Repo...").
    # Isliye chhote labels + do rows.
    keyboard = [
        [
            InlineKeyboardButton("↩️ Undo", callback_data="undo"),
            InlineKeyboardButton("📊 Report", callback_data="report")
        ],
        [
            InlineKeyboardButton("📜 Statement", callback_data="stmt_range_week")
        ]
    ]
    return InlineKeyboardMarkup(keyboard)

def get_statement_range_keyboard():
    keyboard = [
        [
            InlineKeyboardButton("📅 Aaj", callback_data="stmt_range_today"),
            InlineKeyboardButton("🗓️ Is hafte", callback_data="stmt_range_week")
        ],
        [
            InlineKeyboardButton("📊 Is mahine", callback_data="stmt_range_month"),
            InlineKeyboardButton("⏪ Pichla mahina", callback_data="stmt_range_prev_month")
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
        context.user_data['split'] = {"step": "amount"}
        context.user_data['action'] = 'split'
        await query.edit_message_text(
            "💸 <b>Split bill</b>\n\n"
            "Bill ka total kitna tha? Sirf amount likho (jaise <code>600</code>).\n"
            "Cancel karne ke liye <code>cancel</code> bhejo.",
            parse_mode="HTML",
        )
        return WAITING_FOR_INPUT
    elif data == "who_owes":
        await query.edit_message_text(await calculate_owed(user.id), parse_mode="HTML")
        return ConversationHandler.END
    elif data == "report":
        await send_report(query.message, user.id, user.full_name)
        return ConversationHandler.END
    elif data == "undo":
        msg = await perform_undo(user.id)
        await query.edit_message_text(msg, parse_mode="HTML")
        return ConversationHandler.END
    elif data == "stmt_menu":
        await query.message.reply_text("Select statement range:", reply_markup=get_statement_range_keyboard())
        return ConversationHandler.END
    elif data.startswith("stmt_range_"):
        r_type = data.replace("stmt_range_", "")
        await send_statement(query.message, user.id, range_type=r_type, as_document=False)
        return ConversationHandler.END
    elif data.startswith("stmt_doc_"):
        r_type = data.replace("stmt_doc_", "")
        await send_statement(query.message, user.id, range_type=r_type, as_document=True)
        return ConversationHandler.END

    return ConversationHandler.END

async def calculate_owed(telegram_id: int) -> str:
    db_user = upsert_user(telegram_id, "User")
    if not db_user:
        return "User not found."
    
    txs = get_active_udhaar_transactions(db_user['id'])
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
            # parse_mode HTML me &, <, > escape nahi hua to Telegram message reject karta hai.
            safe_person = html.escape(person)
            if bal > 0:
                lines.append(f"• <b>{safe_person}</b> owes you ₹{bal:.2f}")
            else:
                lines.append(f"• You owe <b>{safe_person}</b> ₹{abs(bal):.2f}")
                
    if not lines:
        return "You are all settled up! 🎉"
    return "🤝 <b>Pending Udhaar:</b>\n\n" + "\n".join(lines)

async def owed_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    msg = await calculate_owed(update.effective_user.id)
    await update.message.reply_html(msg)

async def perform_undo(telegram_id: int) -> str:
    db_user = upsert_user(telegram_id, "User")
    if not db_user:
        return "User not found."
        
    deleted_tx = soft_delete_latest_transaction(db_user['id'])
    if deleted_tx and deleted_tx.get("blocked"):
        return (
            "⚠️ <b>Undo nahi kiya gaya.</b>\n\n"
            "Database ke <code>transactions</code> table me <code>deleted_at</code> column nahi hai, "
            "aur main aapki entry permanently delete nahi karunga.\n\n"
            "Supabase → Table Editor → <code>transactions</code> → <b>New column</b>: "
            "name <code>deleted_at</code>, type <code>timestamptz</code>. "
            "Uske baad Undo dobara dabaiye."
        )
    if not deleted_tx:
        return "Nothing to undo."
        
    amt = deleted_tx.get('amount', 0)
    cat = deleted_tx.get('category', 'Transaction')
    desc = deleted_tx.get('description', '')
    desc_str = f" ({html.escape(str(desc))})" if desc else ""
    return f"🗑️ <b>Undone:</b> ₹{amt:.2f} · {cat}{desc_str}"

async def undo_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    msg = await perform_undo(update.effective_user.id)
    await update.message.reply_html(msg)

async def send_report(message_obj, telegram_id, name):
    db_user = upsert_user(telegram_id, name)
    
    total, top_categories = get_month_expense_summary(db_user['id']) if db_user else (0.0, [])
    
    cat_text = ""
    if top_categories:
        cat_lines = [f"• {c}: ₹{a:.2f}" for c, a in top_categories]
        cat_text = "\n\n<b>Top Categories:</b>\n" + "\n".join(cat_lines)
        
    warn = storage_warning()
    warn_text = f"\n\n{warn}" if warn else ""
    await message_obj.reply_html(
        f"📊 <b>Monthly Summary</b>\n"
        f"Total Spent: <b>₹{total:.2f}</b>"
        f"{cat_text}\n\n"
        f"🧾 <b>Full statement:</b> /statement bhejo — range chun ke card generate ho jayega."
        f"{warn_text}"
    )

async def report_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await send_report(update.message, update.effective_user.id, update.effective_user.full_name)

async def send_statement(message_obj, telegram_id: int, range_type: str = "week", as_document: bool = False):
    wait_msg = await message_obj.reply_text("⏳ Generating statement...")
    try:
        db_user = upsert_user(telegram_id, "User")
        if not db_user:
            await wait_msg.edit_text("User account not found.")
            return

        png_bytes, summary_text, count = await generate_statement_image_for_user(db_user["id"], range_type)
        if count == 0 or png_bytes is None:
            warn = storage_warning()
            warn_tail = f"\n\n{warn}" if warn else ""
            keyboard = InlineKeyboardMarkup([
                [
                    InlineKeyboardButton("🗓️ Is hafte", callback_data="stmt_range_week"),
                    InlineKeyboardButton("📊 Is mahine", callback_data="stmt_range_month")
                ],
                [
                    InlineKeyboardButton("⏪ Pichla mahina", callback_data="stmt_range_prev_month")
                ]
            ])
            read_warn = read_error_warning()
            if read_warn:
                # Read hi fail hua hai to "koi entry nahi mili" jhooth hai — asli dikkat batao.
                await wait_msg.edit_text(
                    "❌ <b>Statement nahi ban paya.</b>\n"
                    "Database se data padha nahi ja saka, isliye list khaali lag rahi hai.\n\n"
                    f"<code>{html.escape(read_warn)}</code>" + warn_tail,
                    parse_mode="HTML",
                    reply_markup=keyboard
                )
                return
            await wait_msg.edit_text(
                "❌ <b>Is range me koi entry nahi mili.</b>\nKoi doosri range select karke dekhein:" + warn_tail,
                parse_mode="HTML",
                reply_markup=keyboard
            )
            return

        buttons = []
        if not as_document:
            buttons.append([InlineKeyboardButton("📄 Original Document (High Quality)", callback_data=f"stmt_doc_{range_type}")])
        
        # Range switcher buttons
        range_buttons = []
        for r_key, r_label in [("today", "📅 Aaj"), ("week", "🗓️ Is hafte"), ("month", "📊 Is mahine"), ("prev_month", "⏪ Pichla")]:
            if r_key != range_type:
                range_buttons.append(InlineKeyboardButton(r_label, callback_data=f"stmt_range_{r_key}"))
        if range_buttons:
            buttons.append(range_buttons)

        reply_markup = InlineKeyboardMarkup(buttons)
        image_io = io.BytesIO(png_bytes)
        filename = f"moneymate_statement_{range_type}.png"
        image_io.name = filename

        try:
            await wait_msg.delete()
        except Exception:
            pass

        if as_document:
            await message_obj.reply_document(
                document=image_io,
                filename=filename,
                caption=summary_text,
                parse_mode="HTML",
                reply_markup=reply_markup
            )
        else:
            await message_obj.reply_photo(
                photo=image_io,
                caption=summary_text,
                parse_mode="HTML",
                reply_markup=reply_markup
            )
    except Exception as e:
        logger.error(f"Error generating statement: {e}", exc_info=True)
        await wait_msg.edit_text(f"❌ Statement generate karne me dikkat aayi: {e}")

async def statement_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    args = context.args
    r_type = "week"
    if args:
        arg_lower = args[0].lower()
        if arg_lower in ("today", "aaj"):
            r_type = "today"
        elif arg_lower in ("month", "mahina"):
            r_type = "month"
        elif arg_lower in ("prev", "previous", "pichla", "prev_month"):
            r_type = "prev_month"
    await send_statement(update.message, user.id, range_type=r_type, as_document=False)

# Chhoti "hello / kaise ho yaar" type messages - inhe transaction samajhne ki zarurat nahi.
GREETING_RE = re.compile(
    r"\b(hello|hi|hey|namaste|pranam|hii|hlo|yo|kaise ho|kya haal|good morning|good evening|suprabhat)\b",
    re.IGNORECASE,
)


def _is_greeting(text_lower: str) -> bool:
    if len(text_lower.split()) > 5 or re.search(r"\d", text_lower):
        return False
    return bool(GREETING_RE.search(text_lower))


# Statement sirf tab khule jab user sawaal/maang kar raha ho ("kitna kharch hua?",
# "report dikhao") - bas "kharch hua" bolne par nahi.
STATEMENT_ASK_RE = re.compile(
    r"\b(kitna|kitne|kitni|hisaab|hisab|statement|dikhao|dikha\s*do|batao|summary|report)\b",
    re.IGNORECASE,
)
STATEMENT_MONEY_RE = re.compile(
    r"\b(kharch|kharcha|kharchaa|spend|spent|expense|report|statement|hisaab|hisab|total|paise|paisa)\b",
    re.IGNORECASE,
)


def _is_statement_request(text_lower: str) -> bool:
    """Sawaal jaisa money message -> statement. Simple ''kharch hua'' -> chat."""
    if re.search(r"\d", text_lower):
        return False
    money = bool(STATEMENT_MONEY_RE.search(text_lower))
    question = "?" in text_lower or bool(STATEMENT_ASK_RE.search(text_lower))
    return money and question


# Saved entry par ek chhota reaction - insaan jaisa feel. Fail ho to ignore.
REACTION_EMOJI = {
    "expense": "👍",
    "income": "🎉",
    "lent": "🤝",
    "borrowed": "🤝",
    "settle_received": "✅",
    "settle_paid": "✅",
    "self_transfer": "🔄",
    "investment": "📈",
}


async def _react_to_saved(update: Update, parsed_list: list) -> None:
    if not parsed_list or not update.message:
        return
    emoji = REACTION_EMOJI.get(parsed_list[0].intent, "👍")
    try:
        await update.message.set_reaction([ReactionTypeEmoji(emoji=emoji)])
    except Exception as e:  # reactions optional hain, reply na ruke
        logger.debug("Reaction set nahi hui: %s", e)


# Free text me undo maangna ("ye undo kar do", "dono entries hata do") — aise message
# ko transaction samajhna galat tha, isliye pehle undo chalta hai.
UNDO_INTENT_RE = re.compile(
    r"\b(undo|hata\s*do|hata\s*de|hatao|delete\s*kar\s*do|delete\s*kar|mita\s*do|remove\s*kar\s*do|nikal\s*do)\b",
    re.IGNORECASE,
)
UNDO_TWO_RE = re.compile(r"\b(dono|dono\s+entries|dono\s+entry|both|do\s+entries|do\s+entry)\b", re.IGNORECASE)
UNDO_N_RE = re.compile(r"\b(\d+)\s*(?:entries|entry|transactions|transaction)\b", re.IGNORECASE)


def _undo_count(text_lower: str) -> int:
    """Kitni entries hatani hain: 'dono' = 2, '3 entries' = 3, warna 1."""
    if UNDO_TWO_RE.search(text_lower):
        return 2
    match = UNDO_N_RE.search(text_lower)
    if match:
        return max(1, min(10, int(match.group(1))))
    return 1


async def perform_undo_many(telegram_id: int, count: int) -> str:
    """Ek ya zyada latest entries soft-delete karo (column na ho to blocked message)."""
    messages = []
    for _ in range(max(1, count)):
        message = await perform_undo(telegram_id)
        if message == "Nothing to undo." or "Undo nahi kiya gaya" in message:
            if not messages:
                return message
            messages.append("ℹ️ Uske pehle koi entry nahi thi.")
            break
        messages.append(message)
    return "\n".join(messages)


_QUOTED_PATTERNS = (
    re.compile(r"\(([^()]*)\)"),
    re.compile(r'"([^"]*)"'),
    re.compile("“([^”]*)”"),
    re.compile("‘([^’]*)’"),
)
_NUMBER_RE = re.compile(r"\d+(?:\.\d+)?")
_STOPWORDS = {
    "the", "and", "for", "this", "that", "ye", "woh", "wo", "kar", "karo", "do", "de",
    "dono", "entry", "entries", "transaction", "transactions", "undo", "delete", "remove",
    "hata", "hatao", "mita", "nikal", "rs", "rupaye", "rupees", "inr", "only", "ke", "ki",
    "ka", "se", "me", "mein", "tha", "hai", "hua", "hui", "gaya", "gayi", "wala", "wali",
    "ko", "par", "bhi", "mil", "mile", "mila", "gaye", "diya", "diye",
}


def _extract_quoted(text: str) -> str | None:
    """Message me bracket/quotes ke andar likhi entry nikalo."""
    best = None
    for pattern in _QUOTED_PATTERNS:
        match = pattern.search(text)
        if match and match.group(1).strip():
            if best is None or match.start(1) < best.start(1):
                best = match
    return best.group(1).strip() if best else None


def _target_amounts(quoted: str) -> list[float]:
    """Quoted text ke numbers - jod se pehle (300, 350) aur jod ke baad (650) dono."""
    amounts: list[float] = []
    for source in (quoted, collapse_amount_sums(quoted)):
        for raw in _NUMBER_RE.findall(source):
            value = float(raw)
            if 0 < value < 10_000_000 and value not in amounts:
                amounts.append(value)
    return amounts


def _words(text: str) -> set[str]:
    return {w for w in re.findall(r"[a-zA-Z]{3,}", text.lower()) if w not in _STOPWORDS}


def _tx_tokens(tx: dict) -> set[str]:
    text = " ".join(
        str(tx.get(key) or "") for key in ("description", "note", "person", "category")
    )
    return _words(text)


def plan_specific_undo(recent: list[dict], quoted: str, count: int = 1) -> list[dict]:
    """Quoted text se match hone wali specific entries chuno (latest nahi)."""
    amounts = _target_amounts(quoted)
    tokens = _words(quoted)
    picks: list[dict] = []

    if amounts:
        for amount in amounts:
            for tx in recent:
                if any(tx.get("id") == picked.get("id") for picked in picks):
                    continue
                try:
                    tx_amount = float(tx.get("amount") or 0)
                except (TypeError, ValueError):
                    continue
                if abs(tx_amount - amount) > 0.5:
                    continue
                # Description ka ek shabd bhi match ho to hi pakka (duplicate amounts se bachne ke liye).
                if tokens and not (_tx_tokens(tx) & tokens):
                    continue
                picks.append(tx)
                break
        if picks:
            return picks[:10]

    if tokens:
        scored = [(len(_tx_tokens(tx) & tokens), tx) for tx in recent]
        scored = [item for item in scored if item[0] > 0]
        scored.sort(key=lambda item: item[0], reverse=True)
        return [tx for _, tx in scored[: max(1, count)]]

    return []


async def perform_specific_undo(telegram_id: int, quoted: str, count: int = 1) -> str:
    """Quoted entry ko dhoondh ke sirf wahi (ya wahi dono) soft delete karo."""
    db_user = upsert_user(telegram_id, "User")
    if not db_user:
        return "User not found."

    recent = get_recent_transactions(db_user["id"], 30)
    picks = plan_specific_undo(recent, quoted, count)
    if not picks:
        lines = ["🔍 Is text se koi entry match nahi hui - kuch delete nahi kiya."]
        if recent:
            lines.append("\n<b>Last entries:</b>")
            for tx in recent[:3]:
                desc = tx.get("description") or tx.get("note") or ""
                desc_str = f" ({html.escape(str(desc))})" if desc else ""
                lines.append(f"• ₹{float(tx.get('amount') or 0):.2f} · {tx.get('category') or 'Other'}{desc_str}")
            lines.append("\nBracket me thoda exact text likh ke dobara bolo.")
        return "\n".join(lines)

    deleted = []
    for tx in picks:
        result = soft_delete_transaction(db_user["id"], tx["id"])
        if result and result.get("blocked"):
            if not deleted:
                return (
                    "⚠️ <b>Undo nahi kiya gaya.</b>\n\n"
                    "Database ke <code>transactions</code> table me <code>deleted_at</code> column nahi hai, "
                    "aur main aapki entry permanently delete nahi karunga.\n\n"
                    "Supabase → Table Editor → <code>transactions</code> → <b>New column</b>: "
                    "name <code>deleted_at</code>, type <code>timestamptz</code>."
                )
            break
        if result:
            deleted.append(result)

    if not deleted:
        return "Nothing to undo."

    lines = []
    for tx in deleted:
        desc = tx.get("description") or tx.get("note") or ""
        desc_str = f" ({html.escape(str(desc))})" if desc else ""
        lines.append(
            f"🗑️ <b>Undone:</b> ₹{float(tx.get('amount') or 0):.2f} · {tx.get('category') or 'Transaction'}{desc_str}"
        )
    return "\n".join(lines)


# ------------------------------------------------------------------ Split bill
_SPLIT_AMOUNT_RE = re.compile(r"(\d[\d,]*(?:\.\d+)?)")
_SPLIT_NAMES_SEP_RE = re.compile(
    r"\s*(?:,|;|/|&|\+|\band\b|\baur\b|\bwith\b|\bke\s*saath\b|\bke\s*sath\b)\s*",
    re.IGNORECASE,
)
_SPLIT_CANCEL_WORDS = {"cancel", "cancel karo", "chhodo", "band", "band karo", "rehne do"}


def _split_parse_amount(text: str):
    match = _SPLIT_AMOUNT_RE.search(text.replace("₹", " "))
    if not match:
        return None
    try:
        value = float(match.group(1).replace(",", ""))
    except ValueError:
        return None
    if value <= 0 or value > 10_000_000:
        return None
    return round(value, 2)


def _split_parse_names(text: str) -> list[str]:
    parts = _SPLIT_NAMES_SEP_RE.split(text)
    names: list[str] = []
    for part in parts:
        name = " ".join(part.split()).strip(" .")
        if not name or not re.search(r"[A-Za-z\u0900-\u097F]", name):
            continue
        name = name[:40].title() if name.islower() else name[:40]
        if name.lower() not in {n.lower() for n in names}:
            names.append(name)
    return names[:20]


async def handle_split_input(update: Update, context: ContextTypes.DEFAULT_TYPE, text: str) -> int:
    """Split button ka 2-step flow: pehle amount, phir dost ke naam."""
    state = context.user_data.get('split') or {"step": "amount"}
    text_lower = text.lower().strip()

    if text_lower in _SPLIT_CANCEL_WORDS:
        context.user_data.pop('split', None)
        await update.message.reply_text("Theek hai, split cancel kar diya. /menu se dobara shuru karo.")
        return ConversationHandler.END

    if state.get("step") == "amount":
        amount = _split_parse_amount(text)
        if amount is None:
            await update.message.reply_text(
                "Bill ka amount samajh nahi aaya. Sirf number likho, jaise <code>600</code>.",
                parse_mode="HTML",
            )
            return WAITING_FOR_INPUT
        context.user_data['split'] = {"step": "people", "amount": amount}
        await update.message.reply_text(
            f"₹{amount:g} ka bill. Ab batayein kis-kis ke sath split karna hai?\n"
            "Naam comma se likhein (jaise: Rahul, Amit). Aap khud bhi count me hain.",
        )
        return WAITING_FOR_INPUT

    # step == people
    amount = float(state.get("amount") or 0)
    names = _split_parse_names(text)
    if not names:
        await update.message.reply_text(
            "Koi naam samajh nahi aaya. Naam comma se likho, jaise: Rahul, Amit",
        )
        return WAITING_FOR_INPUT

    context.user_data.pop('split', None)
    context.user_data.pop('action', None)

    total_people = len(names) + 1  # aap + dost
    per_head = round(amount / total_people, 2)
    own_share = round(amount - per_head * len(names), 2)  # rounding drift aapke hisse me

    db_user = upsert_user(update.effective_user.id, update.effective_user.full_name)
    if not db_user:
        await update.message.reply_text("⚠️ Could not initialize user account. Please try /start first.")
        return ConversationHandler.END

    note = f"Split bill ({total_people} log)"
    save_transaction(db_user["id"], {
        "amount": own_share,
        "category": "Other",
        "transaction_type": "expense",
        "note": note,
    })
    for name in names:
        save_transaction(db_user["id"], {
            "amount": per_head,
            "category": "Other",
            "transaction_type": "lent",
            "note": "Split bill",
            "person": name,
        })

    lines = [
        f"✅ <b>₹{amount:g} ÷ {total_people} = ₹{per_head:g} har ek</b>",
        "",
        f"• Aapka hissa: <b>₹{own_share:g}</b> expense note hua",
    ]
    for name in names:
        lines.append(f"• {html.escape(name)} se <b>₹{per_head:g}</b> lena baaki (udhaar)")
    lines.append("\n/owed se poora udhaar dekho.")
    warn = storage_warning()
    if warn:
        lines.append(f"\n{warn}")
    await update.message.reply_html("\n".join(lines))
    return ConversationHandler.END


async def handle_text(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    user = update.effective_user
    text = update.message.text
    text_lower = text.lower().strip()

    # Split button ka flow pehle chalta hai (normal expense parse nahi karna).
    if context.user_data.get('split'):
        return await handle_split_input(update, context, text)
    
    if text_lower in ("monthly report", "report"):
        await send_report(update.message, user.id, user.full_name)
        return ConversationHandler.END

    # Friendly greeting detection
    if _is_greeting(text_lower):
        await update.message.reply_html(
            "👋 <b>Namaste! Main MoneyMate hoon.</b>\n\n"
            "Aap mujhe naturally apna kharcha ya udhaar likhkar bhej sakte hain, jaise:\n"
            "• <code>100 ka petrol bharvaya</code>\n"
            "• <code>20 ki chai</code>\n"
            "• <code>Rahul ko 1000 udhaar diye</code>\n"
            "• <code>Rahul ne 500 wapis diye</code>\n\n"
            "Statement dekhne ke liye <b>/hisab</b> ya <b>/menu</b> dabayein! 🚀"
        )
        return ConversationHandler.END

    # Natural language statement request detection (if message does not contain transaction digits)
    if UNDO_INTENT_RE.search(text_lower):
        # "ye undo kar do" / "dono entries hata do": entry banao mat, hatao.
        # Bracket me entry likhi ho to sirf wahi specific entry hatao.
        quoted = _extract_quoted(text)
        if quoted:
            undo_message = await perform_specific_undo(user.id, quoted, _undo_count(text_lower))
        else:
            undo_message = await perform_undo_many(user.id, _undo_count(text_lower))
        await update.message.reply_html(undo_message)
        return ConversationHandler.END

    if _is_statement_request(text_lower):
        r_type = "week"
        if "aaj" in text_lower or "today" in text_lower:
            r_type = "today"
        elif "pichla" in text_lower or "last month" in text_lower or "prev" in text_lower:
            r_type = "prev_month"
        elif "mahina" in text_lower or "month" in text_lower or "mahine" in text_lower:
            r_type = "month"
        await send_statement(update.message, user.id, range_type=r_type, as_document=False)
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
        current_time = get_now_ist().isoformat()
        parsed_list = await asyncio.to_thread(parse_expense_text, text, current_time)
        
        if not parsed_list:
            # Transaction nahi mila: seedha error dene ki jagah insaan ki tarah baat karo.
            chat_reply = await asyncio.to_thread(
                generate_chat_reply, text, current_time, user.full_name
            )
            if chat_reply:
                await wait_msg.edit_text(chat_reply)
            else:
                await wait_msg.edit_text(
                    "Ye kharcha nahi laga 🙂\n\n"
                    "Kuch likhna ho to amount ke saath bhejo — jaise <code>100 petrol</code> "
                    "ya <code>20 ki chai</code>.\n"
                    "Summary ke liye /report, statement card ke liye /statement.",
                    parse_mode="HTML",
                )
            return ConversationHandler.END
            
        for parsed in parsed_list:
            if parsed.needs_clarification and parsed.question:
                context.user_data['needs_clarification'] = True
                context.user_data['pending_text'] = text
                await wait_msg.edit_text(f"🤔 {parsed.question}")
                return WAITING_FOR_INPUT
            
        db_user = upsert_user(user.id, user.full_name)
        chat = update.effective_chat
        is_group = bool(chat and chat.type in ("group", "supergroup"))
        group_chat_id = str(chat.id) if is_group else None
        if db_user:
            replies = []
            for parsed in parsed_list:
                tx_data = parsed.model_dump()
                tx_data['transaction_type'] = parsed.intent
                if group_chat_id:
                    tx_data['chat_id'] = group_chat_id
                if parsed.person:
                    tx_data['person'] = parsed.person
                save_transaction(db_user['id'], tx_data)
                dt_str = get_now_ist().strftime("%d %b, %I:%M %p")
                if parsed.date:
                    try:
                        dt_obj = datetime.fromisoformat(parsed.date.replace("Z", "+00:00")).astimezone(KOLKATA_TZ)
                        dt_str = dt_obj.strftime("%d %b, %I:%M %p")
                    except Exception:
                        pass

                if parsed.intent == "self_transfer":

                    emoji = "🔄"
                    label = f"Self Transfer · {parsed.note} (Kharcha nahi maana gaya)"
                elif parsed.intent == "investment":
                    emoji = "📈"
                    label = f"Investment · {parsed.note}"
                elif parsed.intent == "borrowed" and parsed.person:
                    emoji = "🔴"
                    label = f"Udhaar ({parsed.person} ko dena baaki)"
                elif parsed.intent == "lent" and parsed.person:
                    emoji = "🔴"
                    label = f"Udhaar ({parsed.person} se lena baaki)"
                elif parsed.intent == "settle_received" and parsed.person:
                    emoji = "🟢"
                    label = f"Udhaar wapsi ({parsed.person} se mila)"
                elif parsed.intent == "settle_paid" and parsed.person:
                    emoji = "🔴"
                    label = f"Udhaar chukaya ({parsed.person} ko diya)"
                else:
                    emoji = "🔴" if parsed.intent in ["expense", "lent", "settle_paid"] else "🟢"
                    note_str = f" · {parsed.note}" if parsed.note else ""
                    person_str = f" ({parsed.person})" if parsed.person else ""
                    label = f"{parsed.category}{note_str}{person_str}"

                replies.append(f"{emoji} ₹{parsed.amount:g} {label} — note kar liya · 🕒 {dt_str}")

            
            await _react_to_saved(update, parsed_list)
            reply_text = "\n".join(replies)
            warn = storage_warning()
            if warn:
                reply_text += f"\n\n{warn}"
            if is_group:
                reply_text += "\n\n👥 Ye group trip ledger me bhi add hua — total ke liye /trip"
            if len(parsed_list) > 1:
                await wait_msg.edit_text(f"✅ {len(parsed_list)} entries note kar li:\n\n{reply_text}", reply_markup=get_post_action_keyboard())
            else:
                await wait_msg.edit_text(f"✅ {reply_text}", reply_markup=get_post_action_keyboard())
        else:
            await wait_msg.edit_text("⚠️ Could not initialize user account. Please try /start first.")
        
    except Exception as e:
        logger.error(f"Error parsing: {e}")
        await wait_msg.edit_text("❌ Is message ko record karne me problem aayi. Please format check karein, e.g. <code>100 petrol</code> ya <code>Rahul ko 500</code>.", parse_mode="HTML")
        
    return ConversationHandler.END

async def help_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_html(
        "🆘 <b>MoneyMate Help</b>\n\n"
        "Bas apna kharcha normal message me likhein:\n"
        "• <code>100 ka petrol</code>\n"
        "• <code>20 ki chai</code>\n"
        "• <code>Rahul ko 500 diye</code>\n"
        "• <code>30 november ko 2565 bill</code>\n\n"
        "<b>Commands:</b>\n"
        "/start — account + main menu\n"
        "/menu — buttons wala menu\n"
        "/owed — pending udhaar\n"
        "/report — is mahine ka summary\n"
        "/statement — statement card\n"
        "/hisab — poori history\n"
        "/trip — group trip ka total (group me)\n"
        "/undo — last entry hatao\n"
        "/stop — greetings band karo\n"
        "/resume — greetings chalu karo\n"
        "/help — ye madad"
    )

async def trip_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """/trip — group ke travel ledger ka total, kisne kitna diya, settle-up."""
    chat = update.effective_chat
    if not chat or chat.type not in ("group", "supergroup"):
        await update.message.reply_html(
            "ℹ️ <b>/trip group ke liye hai.</b>\n\n"
            "Mujhe kisi group (jaise travel trip) me add karo, wahan sab entries "
            "ek hi ledger me jayengi. Private chat me aapka personal hisaab chalta hai."
        )
        return
    summary = get_group_summary(str(chat.id))
    await update.message.reply_html(format_trip_summary(summary))


async def stop_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """/stop — good morning/night type messages band karo."""
    ok = set_greetings_enabled(update.effective_user.id, False)
    if ok:
        await update.message.reply_text("Theek hai 👍 Ab main khud se greeting nahi bhejunga. Wapas chalu karne ke liye /resume.")
    else:
        await update.message.reply_text("Abhi ye setting save nahi ho payi — thodi der baad try karo.")


async def resume_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    ok = set_greetings_enabled(update.effective_user.id, True)
    if ok:
        await update.message.reply_text("Done ✅ Ab aapko din me ek baar greeting milegi.")
    else:
        await update.message.reply_text("Abhi ye setting save nahi ho payi — thodi der baad try karo.")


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
            CommandHandler("help", help_command),
            CommandHandler("trip", trip_command),
            CommandHandler("stop", stop_command),
            CommandHandler("resume", resume_command),
            CommandHandler("owed", owed_command),
            CommandHandler("undo", undo_command),
            CommandHandler("report", report_command),
            CommandHandler("statement", statement_command),
            CommandHandler("hisab", statement_command),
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
            CommandHandler("help", help_command),
            CommandHandler("trip", trip_command),
            CommandHandler("stop", stop_command),
            CommandHandler("resume", resume_command),
            CommandHandler("owed", owed_command),
            CommandHandler("undo", undo_command),
            CommandHandler("report", report_command),
            CommandHandler("statement", statement_command),
            CommandHandler("hisab", statement_command),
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
