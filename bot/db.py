"""
bot/db.py — Database ka ek hi darwaza (poora project sirf yahin se DB chhoota hai).

Do storage hain:
1. Supabase (asli database) — SUPABASE_URL + SUPABASE_SERVICE_KEY se judta hai.
2. SQLite fallback (bot/moneymate_local.db) — sirf emergency ke liye. Render par
   ye file har deploy pe mit jati hai, isliye isko permanent storage na samjho.

storage_status() / storage_warning() batate hain ki abhi kaunsa storage chal
raha hai — /health aur bot ke replies isi se user ko warning dikhate hain.
"""

import logging
import os
import sqlite3
import time
import uuid
from datetime import datetime
from urllib.parse import urlparse
from zoneinfo import ZoneInfo

from dotenv import load_dotenv
from supabase import Client, create_client

load_dotenv()
logger = logging.getLogger(__name__)

KOLKATA_TZ = ZoneInfo("Asia/Kolkata")

def get_now_ist() -> datetime:
    return datetime.now(KOLKATA_TZ)

SUPABASE_URL = os.getenv("SUPABASE_URL")
SUPABASE_SERVICE_KEY = os.getenv("SUPABASE_SERVICE_KEY")

supabase: Client = None
if SUPABASE_URL and SUPABASE_SERVICE_KEY and SUPABASE_URL != "your_supabase_project_url":
    try:
        supabase = create_client(SUPABASE_URL, SUPABASE_SERVICE_KEY)
    except Exception as e:
        logger.warning(f"Failed to initialize Supabase client: {e}")
        supabase = None

# Local SQLite fallback setup
DB_FILE = os.path.join(os.path.dirname(__file__), "moneymate_local.db")

def init_local_db():
    conn = sqlite3.connect(DB_FILE)
    cursor = conn.cursor()
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS users (
            id TEXT PRIMARY KEY,
            telegram_id INTEGER UNIQUE,
            name TEXT,
            dashboard_token TEXT,
            created_at TEXT
        )
    ''')
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS transactions (
            id TEXT PRIMARY KEY,
            user_id TEXT,
            amount REAL,
            currency TEXT,
            category TEXT,
            transaction_type TEXT,
            person TEXT,
            note TEXT,
            description TEXT,
            created_at TEXT,
            deleted_at TEXT,
            chat_id TEXT
        )
    ''')
    # Purani local DB file me chat_id column nahi hota - add kar do.
    try:
        cursor.execute("ALTER TABLE transactions ADD COLUMN chat_id TEXT")
    except sqlite3.OperationalError:
        pass
    conn.commit()
    conn.close()

init_local_db()

# Kuch deployments me transactions table par deleted_at column hi nahi hota.
# Us case me "deleted_at IS NULL" filter har query ko error de deta hai aur
# reads chupchaap khaali laut aate hain (statement "koi entry nahi mili").
# Isliye column ek baar probe karke yaad rakhte hain.
_deleted_at_col = {"value": None, "checked_at": 0.0}
_DELETED_AT_RECHECK_SECONDS = 300


_last_read_error = {"at": 0.0, "message": ""}


def _record_read_error(e: Exception) -> None:
    _last_read_error.update(at=time.time(), message=str(e))


def read_error_warning(max_age_seconds: int = 300) -> str:
    """Agar haal hi me Supabase read fail hua hai to warning, warna khaali string."""
    if _last_read_error["at"] and time.time() - _last_read_error["at"] < max_age_seconds:
        return f"Supabase read fail hua: {_last_read_error['message'][:160]}"
    return ""


_schema_cols: dict[tuple[str, str], dict] = {}


def has_column(table: str, column: str, force: bool = False) -> bool:
    """Kisi bhi table/column ka existence (5 min cache) — migration ke bina chalne ke liye."""
    if not supabase:
        return False
    key = (table, column)
    state = _schema_cols.setdefault(key, {"value": None, "checked_at": 0.0})
    now = time.time()
    if not force and state["value"] is not None and now - state["checked_at"] < 300:
        return state["value"]
    try:
        supabase.table(table).select(column).limit(1).execute()
        ok = True
    except Exception as e:
        if "42703" in str(e) or column in str(e):
            logger.error("%s.%s column missing. SQL: ALTER TABLE public.%s ADD COLUMN IF NOT EXISTS %s;", table, column, table, column)
            ok = False
        else:
            # Network/transient: column maan lo, warna galat branch chal jayegi.
            return True
    state.update(value=ok, checked_at=now)
    return ok


def has_transaction_chat_id(force: bool = False) -> bool:
    return has_column("transactions", "chat_id", force)


def has_greeting_columns(force: bool = False) -> bool:
    return has_column("users", "last_greeting", force) and has_column("users", "greetings_enabled", force)


def has_deleted_at_column(force: bool = False) -> bool:
    """transactions table me deleted_at column hai ya nahi (5 min cache)."""
    if not supabase:
        return False
    now = time.time()
    if (
        not force
        and _deleted_at_col["value"] is not None
        and now - _deleted_at_col["checked_at"] < _DELETED_AT_RECHECK_SECONDS
    ):
        return _deleted_at_col["value"]
    try:
        supabase.table("transactions").select("deleted_at").limit(1).execute()
        ok = True
    except Exception as e:
        if "42703" in str(e) or "deleted_at" in str(e):
            logger.error(
                "transactions.deleted_at column missing - soft delete/undo limited. "
                "Fix: ALTER TABLE public.transactions ADD COLUMN IF NOT EXISTS deleted_at timestamptz;"
            )
            ok = False
        else:
            # Network/transient error: column maan lo, warna galat branch chal jayegi.
            return True
    _deleted_at_col.update(value=ok, checked_at=now)
    return ok


def upsert_user(telegram_id: int, name: str) -> dict:
    """Upsert user into Supabase or fallback to local SQLite."""
    # 1. Try Supabase
    if supabase:
        try:
            result = supabase.table("users").select("*").eq("telegram_id", telegram_id).execute()
            if result.data:
                user = result.data[0]
                if not user.get("dashboard_token"):
                    token = str(uuid.uuid4())
                    res = supabase.table("users").update({"dashboard_token": token}).eq("id", user["id"]).execute()
                    if res.data:
                        return res.data[0]
                return user
            
            new_user = {
                "telegram_id": telegram_id,
                "name": name,
                "dashboard_token": str(uuid.uuid4())
            }
            res = supabase.table("users").insert(new_user).execute()
            if res.data:
                return res.data[0]
        except Exception as e:
            logger.warning(f"Supabase upsert_user failed ({e}), using local SQLite.")

    # 2. Local SQLite fallback
    conn = sqlite3.connect(DB_FILE)
    cursor = conn.cursor()
    cursor.execute("SELECT id, telegram_id, name, dashboard_token, created_at FROM users WHERE telegram_id = ?", (telegram_id,))
    row = cursor.fetchone()
    if row:
        user = {"id": row[0], "telegram_id": row[1], "name": row[2], "dashboard_token": row[3], "created_at": row[4]}
        conn.close()
        return user
    
    user_id = str(uuid.uuid4())
    token = str(uuid.uuid4())
    now_str = get_now_ist().isoformat()
    cursor.execute(
        "INSERT INTO users (id, telegram_id, name, dashboard_token, created_at) VALUES (?, ?, ?, ?, ?)",
        (user_id, telegram_id, name, token, now_str)
    )
    conn.commit()
    conn.close()
    return {"id": user_id, "telegram_id": telegram_id, "name": name, "dashboard_token": token, "created_at": now_str}

def save_transaction(user_id: str, tx_data: dict) -> dict:
    """Save transaction into Supabase or fallback to local SQLite."""
    note = tx_data.get("note", "") or ""
    person = tx_data.get("person", "") or ""
    desc = f"[{person}] {note}".strip() if person else note
    now_str = tx_data.get("date") or get_now_ist().isoformat()
    
    new_tx = {
        "user_id": user_id,
        "amount": float(tx_data.get("amount", 0.0)),
        "currency": "INR",
        "category": tx_data.get("category", "Other") or "Other",
        "transaction_type": tx_data.get("transaction_type", "expense"),
        "description": desc,
        "created_at": now_str
    }

    # Group (trip) entry: konsa group is expense ko track kar raha hai.
    chat_id = str(tx_data.get("chat_id") or "").strip()
    if chat_id and has_transaction_chat_id():
        new_tx["chat_id"] = chat_id

    if supabase:
        try:
            res = supabase.table("transactions").insert(new_tx).execute()
            if res.data:
                return res.data[0]
        except Exception as e:
            logger.warning(f"Supabase save_transaction failed ({e}), using local SQLite.")

    # Local SQLite fallback
    tx_id = str(uuid.uuid4())
    new_tx["id"] = tx_id
    new_tx["person"] = person
    new_tx["note"] = note
    new_tx["deleted_at"] = None
    
    conn = sqlite3.connect(DB_FILE)
    cursor = conn.cursor()
    cursor.execute(
        '''INSERT INTO transactions (id, user_id, amount, currency, category, transaction_type, person, note, description, created_at, deleted_at, chat_id)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)''',
        (tx_id, user_id, new_tx["amount"], new_tx["currency"], new_tx["category"], new_tx["transaction_type"], person, note, desc, now_str, None, new_tx.get("chat_id"))
    )
    conn.commit()
    conn.close()
    return new_tx

def get_active_udhaar_transactions(user_id: str) -> list:
    """Get non-deleted udhaar transactions for a user."""
    if supabase:
        try:
            q = supabase.table("transactions").select("*").eq("user_id", user_id)
            if has_deleted_at_column():
                q = q.is_("deleted_at", "null")
            res = q.execute()
            if res.data:
                return res.data
        except Exception as e:
            _record_read_error(e)
            logger.warning(f"Supabase fetch udhaar failed ({e}), checking local SQLite.")

    conn = sqlite3.connect(DB_FILE)
    cursor = conn.cursor()
    cursor.execute(
        '''SELECT id, user_id, amount, currency, category, transaction_type, person, note, description, created_at, deleted_at
           FROM transactions
           WHERE user_id = ? AND deleted_at IS NULL''',
        (user_id,)
    )
    rows = cursor.fetchall()
    conn.close()
    
    txs = []
    for r in rows:
        person = r[6]
        desc = r[8] or ""
        if not person and desc.startswith("[") and "]" in desc:
            person = desc[1:desc.index("]")]
        txs.append({
            "id": r[0], "user_id": r[1], "amount": r[2], "currency": r[3],
            "category": r[4], "transaction_type": r[5], "person": person,
            "note": r[7], "description": desc, "created_at": r[9], "deleted_at": r[10]
        })
    return txs

def soft_delete_latest_transaction(user_id: str) -> dict:
    """Soft delete the user's latest transaction (set deleted_at)."""
    now_iso = get_now_ist().isoformat()
    if supabase:
        try:
            q = supabase.table("transactions").select("*").eq("user_id", user_id)
            if has_deleted_at_column():
                q = q.is_("deleted_at", "null")
            res = q.order("created_at", desc=True).limit(1).execute()
            if res.data:
                tx = res.data[0]
                if has_deleted_at_column(force=True):
                    supabase.table("transactions").update({"deleted_at": now_iso}).eq("id", tx['id']).execute()
                    return tx
                # Column nahi hai to permanently delete karna safe nahi hai.
                logger.error("Undo blocked: transactions.deleted_at column missing; entry NOT deleted.")
                return {"blocked": True, "reason": "deleted_at column missing", "transaction": tx}
        except Exception as e:
            logger.warning(f"Supabase soft_delete failed ({e}), checking local SQLite.")

    conn = sqlite3.connect(DB_FILE)
    cursor = conn.cursor()
    cursor.execute(
        '''SELECT id, amount, category, description, transaction_type
           FROM transactions
           WHERE user_id = ? AND deleted_at IS NULL
           ORDER BY created_at DESC LIMIT 1''',
        (user_id,)
    )
    row = cursor.fetchone()
    if not row:
        conn.close()
        return None

    tx_id = row[0]
    cursor.execute("UPDATE transactions SET deleted_at = ? WHERE id = ?", (now_iso, tx_id))
    conn.commit()
    conn.close()
    return {"id": row[0], "amount": row[1], "category": row[2], "description": row[3], "transaction_type": row[4]}

def get_recent_transactions(user_id: str, limit: int = 30) -> list[dict]:
    """Latest active transactions (naya pehle) - specific entry dhoondhne ke liye."""
    if supabase:
        try:
            q = supabase.table("transactions").select("*").eq("user_id", user_id)
            if has_deleted_at_column():
                q = q.is_("deleted_at", "null")
            res = q.order("created_at", desc=True).limit(limit).execute()
            if res.data:
                return res.data
        except Exception as e:
            _record_read_error(e)
            logger.warning(f"Supabase get_recent_transactions failed ({e}), checking local SQLite.")

    conn = sqlite3.connect(DB_FILE)
    cursor = conn.cursor()
    cursor.execute(
        '''SELECT id, user_id, amount, currency, category, transaction_type, person, note, description, created_at, deleted_at
           FROM transactions
           WHERE user_id = ? AND deleted_at IS NULL
           ORDER BY created_at DESC LIMIT ?''',
        (user_id, limit)
    )
    rows = cursor.fetchall()
    conn.close()
    return [
        {
            "id": r[0], "user_id": r[1], "amount": r[2], "currency": r[3],
            "category": r[4], "transaction_type": r[5], "person": r[6],
            "note": r[7], "description": r[8], "created_at": r[9], "deleted_at": r[10]
        }
        for r in rows
    ]

def soft_delete_transaction(user_id: str, tx_id: str) -> dict:
    """Ek specific transaction soft delete karo (ownership check ke saath)."""
    now_iso = get_now_ist().isoformat()
    if supabase:
        try:
            res = (
                supabase.table("transactions").select("*")
                .eq("id", tx_id).eq("user_id", user_id).execute()
            )
            if not res.data:
                return None
            tx = res.data[0]
            if tx.get("deleted_at"):
                return None
            if has_deleted_at_column(force=True):
                supabase.table("transactions").update({"deleted_at": now_iso}).eq("id", tx_id).eq("user_id", user_id).execute()
                return tx
            # Column nahi hai to permanently delete karna safe nahi hai.
            logger.error("Undo blocked: transactions.deleted_at column missing; entry NOT deleted.")
            return {"blocked": True, "reason": "deleted_at column missing", "transaction": tx}
        except Exception as e:
            logger.warning(f"Supabase soft_delete_transaction failed ({e}), checking local SQLite.")

    conn = sqlite3.connect(DB_FILE)
    cursor = conn.cursor()
    cursor.execute(
        '''SELECT id, amount, category, description, transaction_type
           FROM transactions
           WHERE id = ? AND user_id = ? AND deleted_at IS NULL''',
        (tx_id, user_id)
    )
    row = cursor.fetchone()
    if not row:
        conn.close()
        return None
    cursor.execute("UPDATE transactions SET deleted_at = ? WHERE id = ?", (now_iso, tx_id))
    conn.commit()
    conn.close()
    return {"id": row[0], "amount": row[1], "category": row[2], "description": row[3], "transaction_type": row[4]}

def get_month_expense_summary(user_id: str) -> tuple[float, list[tuple[str, float]]]:
    """Calculate total spent and top 3 categories for the current month."""
    now = get_now_ist()
    start_of_month = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0).isoformat()
    
    txs = []
    if supabase:
        try:
            q = supabase.table("transactions").select("*").eq("user_id", user_id).eq("transaction_type", "expense")
            if has_deleted_at_column():
                q = q.is_("deleted_at", "null")
            res = q.gte("created_at", start_of_month).execute()
            if res.data:
                txs = res.data
        except Exception as e:
            _record_read_error(e)
            logger.warning(f"Supabase get_month_expense_summary failed ({e}), checking local SQLite.")

    if not txs:
        conn = sqlite3.connect(DB_FILE)
        cursor = conn.cursor()
        cursor.execute(
            '''SELECT amount, category FROM transactions
               WHERE user_id = ? AND transaction_type = 'expense' AND deleted_at IS NULL AND created_at >= ?''',
            (user_id, start_of_month)
        )
        rows = cursor.fetchall()
        conn.close()
        txs = [{"amount": r[0], "category": r[1]} for r in rows]

    total = sum(float(tx['amount']) for tx in txs)
    cat_totals = {}
    for tx in txs:
        cat = tx.get('category') or 'Other'
        cat_totals[cat] = cat_totals.get(cat, 0.0) + float(tx['amount'])
        
    top_categories = sorted(cat_totals.items(), key=lambda x: x[1], reverse=True)[:3]
    return total, top_categories

# --- Storage health: is Supabase actually answering? ---
_last_check = {"at": 0.0, "ok": None}

def supabase_reachable(force: bool = False) -> bool:
    """Cached ping so handlers know whether writes really persist."""
    if not supabase:
        return False
    now = time.time()
    if not force and _last_check["ok"] is not None and now - _last_check["at"] < 300:
        return _last_check["ok"]
    try:
        supabase.table("users").select("id").limit(1).execute()
        ok = True
    except Exception as e:
        logger.error(f"Supabase unreachable: {e}")
        ok = False
    _last_check.update(at=now, ok=ok)
    return ok

def supabase_host() -> str:
    """Project host the bot is configured to talk to (public, never the key)."""
    return (urlparse(SUPABASE_URL).hostname or "not set") if SUPABASE_URL else "not set"

def storage_status() -> str:
    if not supabase:
        return "sqlite (Supabase not configured)"
    return "supabase" if supabase_reachable() else "sqlite fallback (Supabase unreachable)"

def storage_warning() -> str:
    """Empty string when entries are persisted in Supabase."""
    if not supabase:
        return "⚠️ Supabase configured nahi hai — entries sirf temporary storage me hain."
    if not supabase_reachable():
        return ("⚠️ Supabase se connection nahi hai — ye data sirf temporary storage me hai "
                "aur bot restart/deploy par chala jayega.")
    return ""

def get_transactions_in_range(user_id: str, start_iso: str, end_iso: str) -> list[dict]:
    """Get active transactions in a date range, newest first."""
    if supabase:
        try:
            q = supabase.table("transactions").select("*").eq("user_id", user_id)
            if has_deleted_at_column():
                q = q.is_("deleted_at", "null")
            res = (
                q.gte("created_at", start_iso)
                .lte("created_at", end_iso)
                .order("created_at", desc=True)
                .execute()
            )
            if res.data:
                return res.data
        except Exception as e:
            _record_read_error(e)
            logger.warning(f"Supabase get_transactions_in_range failed ({e}), checking local SQLite.")

    conn = sqlite3.connect(DB_FILE)
    cursor = conn.cursor()
    cursor.execute(
        '''SELECT id, user_id, amount, currency, category, transaction_type, person, note, description, created_at, deleted_at
           FROM transactions
           WHERE user_id = ? AND deleted_at IS NULL AND created_at >= ? AND created_at <= ?
           ORDER BY created_at DESC''',
        (user_id, start_iso, end_iso)
    )
    rows = cursor.fetchall()
    conn.close()

    txs = []
    for r in rows:
        person = r[6]
        desc = r[8] or ""
        if not person and desc.startswith("[") and "]" in desc:
            person = desc[1:desc.index("]")]
        txs.append({
            "id": r[0], "user_id": r[1], "amount": float(r[2]), "currency": r[3],
            "category": r[4], "transaction_type": r[5], "person": person,
            "note": r[7], "description": desc, "created_at": r[9], "deleted_at": r[10]
        })
    return txs

# ------------------------------------------------------- group / trip ledger
def _user_name(user_id: str) -> str:
    """user_id se naam (group ledger me kisne diya, dikhane ke liye)."""
    if supabase:
        try:
            res = supabase.table("users").select("name").eq("id", user_id).limit(1).execute()
            if res.data:
                return res.data[0].get("name") or "Member"
        except Exception as e:
            logger.warning("user name lookup failed (%s)", e)
    conn = sqlite3.connect(DB_FILE)
    cursor = conn.cursor()
    cursor.execute("SELECT name FROM users WHERE id = ?", (user_id,))
    row = cursor.fetchone()
    conn.close()
    return (row[0] if row and row[0] else "Member")


def get_group_transactions(chat_id: str) -> list[dict]:
    """Ek group (trip) ke saare active entries."""
    if not chat_id:
        return []
    if supabase:
        try:
            q = supabase.table("transactions").select("*").eq("chat_id", str(chat_id))
            if has_deleted_at_column():
                q = q.is_("deleted_at", "null")
            res = q.order("created_at", desc=True).execute()
            return res.data or []
        except Exception as e:
            _record_read_error(e)
            logger.warning("Supabase get_group_transactions failed (%s)", e)

    conn = sqlite3.connect(DB_FILE)
    cursor = conn.cursor()
    try:
        cursor.execute(
            "SELECT id, user_id, amount, category, transaction_type, description, created_at "
            "FROM transactions WHERE chat_id = ? AND deleted_at IS NULL ORDER BY created_at DESC",
            (str(chat_id),),
        )
        rows = cursor.fetchall()
    except sqlite3.OperationalError:
        rows = []
    conn.close()
    return [
        {
            "id": r[0], "user_id": r[1], "amount": r[2], "category": r[3],
            "transaction_type": r[4], "description": r[5], "created_at": r[6],
        }
        for r in rows
    ]


def get_group_summary(chat_id: str) -> dict:
    """Trip ka total, kitne entries, aur kisne kitna diya."""
    txs = get_group_transactions(chat_id)
    expenses = [t for t in txs if (t.get("transaction_type") or "expense") == "expense"]

    total = 0.0
    by_payer: dict[str, float] = {}
    for tx in expenses:
        amount = float(tx.get("amount") or 0)
        total += amount
        payer = tx.get("user_id") or "unknown"
        by_payer[payer] = by_payer.get(payer, 0.0) + amount

    names: dict[str, str] = {}
    payers: dict[str, float] = {}
    for user_id, amount in by_payer.items():
        if user_id not in names:
            names[user_id] = _user_name(user_id)
        name = names[user_id]
        payers[name] = payers.get(name, 0.0) + amount

    return {
        "total": round(total, 2),
        "count": len(expenses),
        "payers": payers,
    }


# ---------------------------------------------------------------- greetings
def get_greeting_users() -> list[dict]:
    """Greeting bhejne ke liye users. Columns missing ho to khaali list + log."""
    if supabase:
        try:
            res = (
                supabase.table("users")
                .select("id, telegram_id, name, last_greeting, greetings_enabled")
                .execute()
            )
            return res.data or []
        except Exception as e:
            _record_read_error(e)
            logger.error(
                "users greeting columns missing (%s). SQL: ALTER TABLE public.users "
                "ADD COLUMN IF NOT EXISTS last_greeting date; ALTER TABLE public.users "
                "ADD COLUMN IF NOT EXISTS greetings_enabled boolean NOT NULL DEFAULT true;",
                e,
            )
            return []

    conn = sqlite3.connect(DB_FILE)
    cursor = conn.cursor()
    try:
        cursor.execute("SELECT id, telegram_id, name FROM users")
        rows = cursor.fetchall()
    except sqlite3.OperationalError:
        rows = []
    conn.close()
    return [
        {"id": r[0], "telegram_id": r[1], "name": r[2], "last_greeting": None, "greetings_enabled": True}
        for r in rows
    ]


def mark_greeted(user_id: str, day_iso: str) -> bool:
    """Aaj ki greeting bhej di - dobara na jaye."""
    if not user_id or not supabase:
        return False
    try:
        supabase.table("users").update({"last_greeting": day_iso}).eq("id", user_id).execute()
        return True
    except Exception as e:
        logger.warning("mark_greeted failed (%s)", e)
        return False


def set_greetings_enabled(telegram_id: int, enabled: bool) -> bool:
    """User /stop ya /resume dabaye to ye flag badalta hai."""
    if not supabase:
        return False
    try:
        res = (
            supabase.table("users")
            .update({"greetings_enabled": bool(enabled)})
            .eq("telegram_id", telegram_id)
            .execute()
        )
        return bool(res.data)
    except Exception as e:
        logger.warning("set_greetings_enabled failed (%s)", e)
        return False
