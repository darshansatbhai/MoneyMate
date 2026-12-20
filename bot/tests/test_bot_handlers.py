"""bot/tests/test_bot_handlers.py — bot.py ke handlers ke tests (no network).

Sab kuch mock hai: Telegram message objects fake hain aur db/parser functions
monkeypatch se replace hote hain, isliye ye tests offline chalte hain.
"""

import asyncio
import os
import sys
from types import SimpleNamespace

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

import bot as bot_module
from parser import ParsedTransaction


# --------------------------------------------------------------------- fakes
class FakeMessage:
    def __init__(self, text=""):
        self.text = text
        self.replies = []
        self.edits = []
        self.photos = []
        self.documents = []
        self.reactions = []
        self.deleted = False

    async def reply_html(self, text, **kwargs):
        self.replies.append((text, kwargs))
        return self

    async def reply_text(self, text, **kwargs):
        self.replies.append((text, kwargs))
        return self

    async def edit_text(self, text, **kwargs):
        self.edits.append((text, kwargs))
        return self

    async def reply_photo(self, **kwargs):
        self.photos.append(kwargs)
        return self

    async def reply_document(self, **kwargs):
        self.documents.append(kwargs)
        return self

    async def delete(self):
        self.deleted = True

    async def set_reaction(self, reaction, **kwargs):
        self.reactions.append(reaction[0].emoji)


class FakeUser:
    def __init__(self, user_id=42, name="Test User"):
        self.id = user_id
        self.full_name = name

    def mention_html(self):
        return "Test"


class FakeUpdate:
    def __init__(self, text="", user_id=42, chat_type="private"):
        self.message = FakeMessage(text)
        self.effective_user = FakeUser(user_id)
        self.effective_chat = SimpleNamespace(id=user_id, type=chat_type)
        self.callback_query = None


class FakeQuery:
    def __init__(self, data, message=None):
        self.data = data
        self.message = message or FakeMessage()
        self.answered = False
        self.edits = []

    async def answer(self):
        self.answered = True

    async def edit_message_text(self, text, **kwargs):
        self.edits.append((text, kwargs))


class FakeContext:
    def __init__(self, args=None):
        self.user_data = {}
        self.args = args or []


def _run(coro):
    return asyncio.run(coro)


# ------------------------------------------------------------------ helpers
def _patch_user(monkeypatch, user=None):
    monkeypatch.setattr(bot_module, "upsert_user", lambda *a, **k: user or {"id": "user-1", "name": "Test"})


def _patch_db_write(monkeypatch):
    saved = []
    monkeypatch.setattr(bot_module, "save_transaction", lambda uid, data: saved.append((uid, data)) or {"id": "tx-1"})
    return saved


# --------------------------------------------------------------- rate limit
def test_rate_limit_allows_twenty_messages_then_blocks():
    user_id = 900001
    bot_module.user_message_times.pop(user_id, None)
    assert all(bot_module.check_rate_limit(user_id) for _ in range(20))
    assert bot_module.check_rate_limit(user_id) is False


# ------------------------------------------------------------- /start, menu
def test_start_creates_user_and_sends_menu(monkeypatch):
    _patch_user(monkeypatch)
    update = FakeUpdate()
    state = _run(bot_module.start(update, FakeContext()))

    assert state == bot_module.ConversationHandler.END
    assert len(update.message.replies) == 1
    text, kwargs = update.message.replies[0]
    assert "Namaste" in text and "MoneyMate" in text
    # 4-row menu (Add Expense/Income, Split/Who Owes, Report/Statement, Undo)
    assert len(kwargs["reply_markup"].inline_keyboard) == 4


def test_post_action_keyboard_keeps_labels_short():
    """Teen lambe buttons ek row me cut ho rahe the — ab 2 rows, chhote labels."""
    rows = bot_module.get_post_action_keyboard().inline_keyboard
    assert len(rows) == 2
    labels = [b.text for row in rows for b in row]
    assert "📊 Report" in labels
    assert all(len(label) <= 16 for label in labels)


# ------------------------------------------------------------- udhaar ledger
def test_calculate_owed_balances_and_escapes_names(monkeypatch):
    _patch_user(monkeypatch)
    txs = [
        {"person": "rahul", "amount": 500.0, "transaction_type": "lent"},
        {"person": "rahul", "amount": 200.0, "transaction_type": "settle_received"},
        {"person": "Anil & Co", "amount": 300.0, "transaction_type": "borrowed"},
    ]
    monkeypatch.setattr(bot_module, "get_active_udhaar_transactions", lambda uid: txs)

    msg = _run(bot_module.calculate_owed(42))

    assert "Rahul" in msg
    assert "₹300.00" in msg  # 500 - 200
    # HTML parse_mode me & escape hona chahiye warna Telegram reject karta hai.
    assert "Anil &amp; Co" in msg


def test_calculate_owed_all_settled(monkeypatch):
    _patch_user(monkeypatch)
    monkeypatch.setattr(bot_module, "get_active_udhaar_transactions", lambda uid: [])
    assert "settled up" in _run(bot_module.calculate_owed(42))


def test_calculate_owed_without_user(monkeypatch):
    monkeypatch.setattr(bot_module, "upsert_user", lambda *a, **k: None)
    assert _run(bot_module.calculate_owed(42)) == "User not found."


# -------------------------------------------------------------------- undo
def test_perform_undo_blocks_when_column_missing(monkeypatch):
    """deleted_at column na ho to entry permanently delete na ho — sirf bataye."""
    _patch_user(monkeypatch)
    monkeypatch.setattr(
        bot_module, "soft_delete_latest_transaction", lambda uid: {"blocked": True}
    )

    msg = _run(bot_module.perform_undo(42))

    assert "Undo nahi kiya gaya" in msg
    assert "deleted_at" in msg
    assert "permanently delete nahi" in msg


def test_perform_undo_nothing_to_undo(monkeypatch):
    _patch_user(monkeypatch)
    monkeypatch.setattr(bot_module, "soft_delete_latest_transaction", lambda uid: None)
    assert _run(bot_module.perform_undo(42)) == "Nothing to undo."


def test_perform_undo_escapes_description(monkeypatch):
    _patch_user(monkeypatch)
    monkeypatch.setattr(
        bot_module,
        "soft_delete_latest_transaction",
        lambda uid: {"id": "tx-1", "amount": 120.5, "category": "Food", "description": "chai <b>"},
    )

    msg = _run(bot_module.perform_undo(42))

    assert "Undone" in msg and "₹120.50" in msg
    assert "chai &lt;b&gt;" in msg


# ------------------------------------------------------------------ report
def test_send_report_shows_total_and_top_categories(monkeypatch):
    _patch_user(monkeypatch)
    monkeypatch.setattr(
        bot_module,
        "get_month_expense_summary",
        lambda uid: (1234.5, [("Food", 800.0), ("Travel", 434.5)]),
    )
    monkeypatch.setattr(bot_module, "storage_warning", lambda: "")

    msg = FakeMessage()
    _run(bot_module.send_report(msg, 42, "Test"))

    text = msg.replies[0][0]
    assert "₹1234.50" in text
    assert "Food: ₹800.00" in text
    assert "Travel: ₹434.50" in text


def test_send_report_appends_storage_warning(monkeypatch):
    _patch_user(monkeypatch)
    monkeypatch.setattr(bot_module, "get_month_expense_summary", lambda uid: (0.0, []))
    monkeypatch.setattr(bot_module, "storage_warning", lambda: "⚠️ SQLite fallback chal raha hai")

    msg = FakeMessage()
    _run(bot_module.send_report(msg, 42, "Test"))

    assert "SQLite fallback" in msg.replies[0][0]


# -------------------------------------------------------------- text handler
def test_handle_text_greeting_does_not_touch_db(monkeypatch):
    def _boom(*a, **k):
        raise AssertionError("greeting par DB call nahi hona chahiye")

    monkeypatch.setattr(bot_module, "upsert_user", _boom)

    update = FakeUpdate("hello", user_id=910001)
    state = _run(bot_module.handle_text(update, FakeContext()))

    assert state == bot_module.ConversationHandler.END
    assert "Namaste! Main MoneyMate hoon" in update.message.replies[0][0]


def test_handle_text_saves_parsed_transaction(monkeypatch):
    _patch_user(monkeypatch)
    saved = _patch_db_write(monkeypatch)
    monkeypatch.setattr(
        bot_module,
        "parse_expense_text",
        lambda text, now: [
            ParsedTransaction(intent="expense", amount=100, category="Travel", note="petrol")
        ],
    )

    update = FakeUpdate("100 ka petrol", user_id=910002)
    state = _run(bot_module.handle_text(update, FakeContext()))

    assert state == bot_module.ConversationHandler.END
    assert len(saved) == 1
    uid, tx_data = saved[0]
    assert uid == "user-1"
    assert tx_data["amount"] == 100
    assert tx_data["transaction_type"] == "expense"
    assert "₹100" in update.message.edits[-1][0]


def test_handle_text_saves_multiple_entries(monkeypatch):
    _patch_user(monkeypatch)
    saved = _patch_db_write(monkeypatch)
    monkeypatch.setattr(
        bot_module,
        "parse_expense_text",
        lambda text, now: [
            ParsedTransaction(intent="expense", amount=100, category="Travel"),
            ParsedTransaction(intent="expense", amount=200, category="Food"),
        ],
    )

    update = FakeUpdate("100 petrol aur 200 coffee", user_id=910003)
    _run(bot_module.handle_text(update, FakeContext()))

    assert [tx["amount"] for _, tx in saved] == [100, 200]
    assert "2 entries note kar li" in update.message.edits[-1][0]


def test_handle_text_reports_when_no_amount_found(monkeypatch):
    _patch_user(monkeypatch)
    monkeypatch.setattr(bot_module, "parse_expense_text", lambda text, now: [])
    # AI reply mock: test me koi network call nahi hona chahiye.
    monkeypatch.setattr(bot_module, "generate_chat_reply", lambda text, now, name: None)

    update = FakeUpdate("bina amount ke kuch likha", user_id=910004)
    _run(bot_module.handle_text(update, FakeContext()))

    text = update.message.edits[-1][0]
    assert "Ye kharcha nahi laga" in text
    assert "100 petrol" in text


def test_handle_text_asks_clarification_and_remembers_text(monkeypatch):
    _patch_user(monkeypatch)
    monkeypatch.setattr(
        bot_module,
        "parse_expense_text",
        lambda text, now: [
            ParsedTransaction(
                intent="expense",
                amount=0,
                category="Other",
                needs_clarification=True,
                question="Kitne ka kharcha hua?",
            )
        ],
    )

    context = FakeContext()
    update = FakeUpdate("kal kuch kharida", user_id=910005)
    state = _run(bot_module.handle_text(update, context))

    assert state == bot_module.WAITING_FOR_INPUT
    assert "Kitne ka kharcha hua?" in update.message.edits[-1][0]
    assert context.user_data["needs_clarification"] is True
    assert context.user_data["pending_text"] == "kal kuch kharida"


# --------------------------------------------------------------- statements
def test_send_statement_reports_read_failure_instead_of_empty(monkeypatch):
    """Supabase read fail ho to 'koi entry nahi mili' jhooth na bole."""
    _patch_user(monkeypatch)

    async def _no_image(uid, range_type):
        return None, "", 0

    monkeypatch.setattr(bot_module, "generate_statement_image_for_user", _no_image)
    monkeypatch.setattr(bot_module, "storage_warning", lambda: "")
    monkeypatch.setattr(
        bot_module, "read_error_warning", lambda: "Supabase read fail hua: connection reset"
    )

    msg = FakeMessage()
    _run(bot_module.send_statement(msg, 42, range_type="week"))

    text = msg.edits[-1][0]
    assert "Database se data padha nahi ja saka" in text
    assert "connection reset" in text


def test_send_statement_sends_photo_when_data_exists(monkeypatch):
    _patch_user(monkeypatch)

    async def _image(uid, range_type):
        return b"png-bytes", "<b>Summary</b>", 2

    monkeypatch.setattr(bot_module, "generate_statement_image_for_user", _image)

    msg = FakeMessage()
    _run(bot_module.send_statement(msg, 42, range_type="prev_month"))

    assert len(msg.photos) == 1
    assert msg.photos[0]["caption"] == "<b>Summary</b>"


def test_send_statement_as_document_uses_reply_document(monkeypatch):
    _patch_user(monkeypatch)

    async def _image(uid, range_type):
        return b"png-bytes", "Summary", 1

    monkeypatch.setattr(bot_module, "generate_statement_image_for_user", _image)

    msg = FakeMessage()
    _run(bot_module.send_statement(msg, 42, range_type="today", as_document=True))

    assert len(msg.documents) == 1
    assert msg.documents[0]["filename"] == "moneymate_statement_today.png"


# ----------------------------------------------------------- button routing
def test_button_add_expense_waits_for_input(monkeypatch):
    _patch_user(monkeypatch)
    update = FakeUpdate(user_id=910006)
    query = FakeQuery("add_expense")
    update.callback_query = query
    context = FakeContext()

    state = _run(bot_module.button_handler(update, context))

    assert state == bot_module.WAITING_FOR_INPUT
    assert context.user_data["action"] == "expense"
    assert query.answered is True


def test_button_report_calls_send_report(monkeypatch):
    _patch_user(monkeypatch)
    called = []

    async def _fake_report(message_obj, telegram_id, name):
        called.append((telegram_id, name))

    monkeypatch.setattr(bot_module, "send_report", _fake_report)
    update = FakeUpdate(user_id=910007)
    update.callback_query = FakeQuery("report")

    state = _run(bot_module.button_handler(update, FakeContext()))

    assert state == bot_module.ConversationHandler.END
    assert called == [(910007, "Test User")]

# ------------------------------------------------- chat replies (Level 2)
def test_handle_text_uses_ai_chat_reply_when_no_transaction(monkeypatch):
    _patch_user(monkeypatch)
    monkeypatch.setattr(bot_module, "parse_expense_text", lambda text, now: [])
    monkeypatch.setattr(
        bot_module, "generate_chat_reply", lambda text, now, name: "Bilkul theek hai 🙂"
    )

    update = FakeUpdate("aaj bahut thak gaya", user_id=920001)
    _run(bot_module.handle_text(update, FakeContext()))

    assert update.message.edits[-1][0] == "Bilkul theek hai 🙂"


def test_handle_text_friendly_fallback_when_ai_fails(monkeypatch):
    _patch_user(monkeypatch)
    monkeypatch.setattr(bot_module, "parse_expense_text", lambda text, now: [])
    monkeypatch.setattr(bot_module, "generate_chat_reply", lambda text, now, name: None)

    update = FakeUpdate("aaj bahut thak gaya", user_id=920002)
    _run(bot_module.handle_text(update, FakeContext()))

    text = update.message.edits[-1][0]
    assert "Ye kharcha nahi laga" in text
    assert "❌" not in text


def test_fuzzy_greeting_does_not_hit_parser(monkeypatch):
    def _boom(*a, **k):
        raise AssertionError("greeting par parser nahi chalta")

    monkeypatch.setattr(bot_module, "parse_expense_text", _boom)
    monkeypatch.setattr(bot_module, "upsert_user", _boom)

    update = FakeUpdate("kaise ho yaar", user_id=920003)
    _run(bot_module.handle_text(update, FakeContext()))

    assert "Namaste! Main MoneyMate hoon" in update.message.replies[0][0]


def test_natural_report_request_opens_statement(monkeypatch):
    called = []

    async def _fake_statement(message_obj, telegram_id, range_type="week", as_document=False):
        called.append(range_type)

    monkeypatch.setattr(bot_module, "send_statement", _fake_statement)

    update = FakeUpdate("is mahine kitna kharch hua", user_id=920004)
    _run(bot_module.handle_text(update, FakeContext()))

    assert called == ["month"]

def test_saved_entry_gets_a_reaction(monkeypatch):
    _patch_user(monkeypatch)
    _patch_db_write(monkeypatch)
    monkeypatch.setattr(
        bot_module,
        "parse_expense_text",
        lambda text, now: [ParsedTransaction(intent="expense", amount=20, category="Food")],
    )

    update = FakeUpdate("20 ki chai", user_id=930001)
    _run(bot_module.handle_text(update, FakeContext()))

    assert update.message.reactions == ["👍"]


def test_reaction_failure_does_not_break_saving(monkeypatch):
    _patch_user(monkeypatch)
    saved = _patch_db_write(monkeypatch)
    monkeypatch.setattr(
        bot_module,
        "parse_expense_text",
        lambda text, now: [ParsedTransaction(intent="expense", amount=20, category="Food")],
    )

    async def _boom(reaction, **kwargs):
        raise RuntimeError("reaction not allowed")

    update = FakeUpdate("20 ki chai", user_id=930002)
    update.message.set_reaction = _boom
    _run(bot_module.handle_text(update, FakeContext()))

    assert len(saved) == 1
    assert "note kar liya" in update.message.edits[-1][0]


def test_statement_not_opened_for_plain_kharch_statement(monkeypatch):
    """"aaj bahut kharch hua" sawaal nahi hai - statement nahi khulna chahiye."""
    called = []

    async def _fake_statement(*a, **k):
        called.append(True)

    monkeypatch.setattr(bot_module, "send_statement", _fake_statement)
    _patch_user(monkeypatch)
    monkeypatch.setattr(bot_module, "parse_expense_text", lambda text, now: [])
    monkeypatch.setattr(bot_module, "generate_chat_reply", lambda text, now, name: "Ohho, sambhalo 🙂")

    update = FakeUpdate("aaj bahut kharch hua", user_id=930003)
    _run(bot_module.handle_text(update, FakeContext()))

    assert called == []
    assert update.message.edits[-1][0] == "Ohho, sambhalo 🙂"


def test_statement_opens_for_short_question(monkeypatch):
    called = []

    async def _fake_statement(message_obj, telegram_id, range_type="week", as_document=False):
        called.append(range_type)

    monkeypatch.setattr(bot_module, "send_statement", _fake_statement)

    update = FakeUpdate("is mahine ka kharcha?", user_id=930004)
    _run(bot_module.handle_text(update, FakeContext()))

    assert called == ["month"]

# ------------------------------------------------------- group trip ledger
def test_group_save_includes_chat_id(monkeypatch):
    _patch_user(monkeypatch)
    saved = _patch_db_write(monkeypatch)
    monkeypatch.setattr(
        bot_module,
        "parse_expense_text",
        lambda text, now: [ParsedTransaction(intent="expense", amount=200, category="Travel")],
    )

    update = FakeUpdate("200 cab", user_id=940001, chat_type="group")
    _run(bot_module.handle_text(update, FakeContext()))

    assert saved[0][1]["chat_id"] == "940001"
    assert "/trip" in update.message.edits[-1][0]


def test_private_save_has_no_chat_id(monkeypatch):
    _patch_user(monkeypatch)
    saved = _patch_db_write(monkeypatch)
    monkeypatch.setattr(
        bot_module,
        "parse_expense_text",
        lambda text, now: [ParsedTransaction(intent="expense", amount=20, category="Food")],
    )

    update = FakeUpdate("20 ki chai", user_id=940002)
    _run(bot_module.handle_text(update, FakeContext()))

    assert "chat_id" not in saved[0][1]


def test_trip_command_in_private_explains_group(monkeypatch):
    update = FakeUpdate("/trip", user_id=940003)
    _run(bot_module.trip_command(update, FakeContext()))

    assert "/trip group ke liye hai" in update.message.replies[0][0]


def test_trip_command_in_group_shows_summary(monkeypatch):
    monkeypatch.setattr(
        bot_module,
        "get_group_summary",
        lambda chat_id: {"total": 2700, "count": 3, "payers": {"Riya": 1200, "Anant": 500, "Papa": 1000}},
    )

    update = FakeUpdate("/trip", user_id=940004, chat_type="group")
    _run(bot_module.trip_command(update, FakeContext()))

    text = update.message.replies[0][0]
    assert "2,700.00" in text
    assert "Anant" in text and "Riya" in text


def test_stop_and_resume_toggle_greetings(monkeypatch):
    calls = []
    monkeypatch.setattr(
        bot_module, "set_greetings_enabled", lambda telegram_id, enabled: calls.append((telegram_id, enabled)) or True
    )

    stop_update = FakeUpdate("/stop", user_id=940005)
    _run(bot_module.stop_command(stop_update, FakeContext()))
    resume_update = FakeUpdate("/resume", user_id=940005)
    _run(bot_module.resume_command(resume_update, FakeContext()))

    assert calls == [(940005, False), (940005, True)]

# ------------------------------------------------- free-text undo requests
def test_undo_count_detection():
    assert bot_module._undo_count("ye undo kar do") == 1
    assert bot_module._undo_count("dono entries hata do") == 2
    assert bot_module._undo_count("both entries delete kar do") == 2
    assert bot_module._undo_count("3 entries hata do") == 3


def test_free_text_undo_does_not_create_entries(monkeypatch):
    """Bracket wala 'ye undo kar do' message entry nahi banata — quoted entries hat jati hain."""
    _patch_user(monkeypatch)

    def _boom(*a, **k):
        raise AssertionError("undo message parse nahi hona chahiye")

    monkeypatch.setattr(bot_module, "parse_expense_text", _boom)
    recent = [
        {"id": "tx-2", "amount": 350.0, "category": "Other", "description": "wapis mile"},
        {"id": "tx-1", "amount": 300.0, "category": "Bills", "description": "mummy se recharge"},
    ]
    monkeypatch.setattr(bot_module, "get_recent_transactions", lambda uid, limit=30: list(recent))
    deleted = []
    monkeypatch.setattr(
        bot_module,
        "soft_delete_transaction",
        lambda uid, tx_id: (deleted.append(tx_id), next(r for r in recent if r["id"] == tx_id))[1],
    )

    update = FakeUpdate("(Mummy se recharge Ke 300 + 350 rs wapis mile) ye undo kar do dono entries", user_id=950001)
    _run(bot_module.handle_text(update, FakeContext()))

    text = update.message.replies[-1][0]
    assert deleted == ["tx-1", "tx-2"]
    assert "Undone" in text
    assert "350.00" in text


def test_free_text_undo_removes_two_entries(monkeypatch):
    _patch_user(monkeypatch)
    monkeypatch.setattr(bot_module, "parse_expense_text", lambda *a, **k: [])
    rows = [
        {"id": "tx-2", "amount": 350.0, "category": "Other", "description": "wapis mile"},
        {"id": "tx-1", "amount": 300.0, "category": "Bills", "description": "mummy se recharge"},
    ]
    monkeypatch.setattr(bot_module, "soft_delete_latest_transaction", lambda uid: rows.pop(0) if rows else None)

    update = FakeUpdate("dono entries undo kar do", user_id=950002)
    _run(bot_module.handle_text(update, FakeContext()))

    text = update.message.replies[-1][0]
    assert "350.00" in text and "300.00" in text
    assert text.count("Undone") == 2


def test_free_text_undo_with_nothing_to_undo(monkeypatch):
    _patch_user(monkeypatch)
    monkeypatch.setattr(bot_module, "soft_delete_latest_transaction", lambda uid: None)

    update = FakeUpdate("undo kar do", user_id=950003)
    _run(bot_module.handle_text(update, FakeContext()))

    assert update.message.replies[-1][0] == "Nothing to undo."


# ---------------------------------------------------- specific entry undo
def test_plan_specific_undo_picks_quoted_entries():
    recent = [
        {"id": "new", "amount": 999.0, "category": "Food", "description": "pizza"},
        {"id": "b", "amount": 350.0, "category": "Other", "description": "wapis mile"},
        {"id": "a", "amount": 300.0, "category": "Bills", "description": "mummy se recharge"},
    ]
    picks = bot_module.plan_specific_undo(
        recent, "Mummy se recharge Ke 300 + 350 rs wapis mile", 2
    )

    assert {p["id"] for p in picks} == {"a", "b"}


def test_specific_undo_deletes_only_quoted_entry(monkeypatch):
    _patch_user(monkeypatch)
    recent = [
        {"id": "new", "amount": 999.0, "category": "Food", "description": "pizza"},
        {"id": "a", "amount": 300.0, "category": "Bills", "description": "mummy se recharge"},
    ]
    deleted_ids = []
    monkeypatch.setattr(bot_module, "get_recent_transactions", lambda uid, limit=30: list(recent))
    monkeypatch.setattr(
        bot_module,
        "soft_delete_transaction",
        lambda uid, tx_id: (deleted_ids.append(tx_id), recent[1])[1],
    )
    monkeypatch.setattr(bot_module, "parse_expense_text", lambda *a, **k: [])

    update = FakeUpdate("(mummy se recharge 300) undo kar do", user_id=950010)
    _run(bot_module.handle_text(update, FakeContext()))

    assert deleted_ids == ["a"]
    assert "300.00" in update.message.replies[-1][0]


def test_specific_undo_reports_no_match(monkeypatch):
    _patch_user(monkeypatch)
    recent = [{"id": "x", "amount": 120.0, "category": "Food", "description": "chai"}]
    monkeypatch.setattr(bot_module, "get_recent_transactions", lambda uid, limit=30: list(recent))

    def _no_delete(uid, tx_id):
        raise AssertionError("match na hone par delete nahi hona chahiye")

    monkeypatch.setattr(bot_module, "soft_delete_transaction", _no_delete)

    update = FakeUpdate("(pizza 700) undo kar do", user_id=950011)
    _run(bot_module.handle_text(update, FakeContext()))

    text = update.message.replies[-1][0]
    assert "match nahi hui" in text
    assert "chai" in text


# --------------------------------------------------------------- split bill
def test_button_split_asks_amount(monkeypatch):
    _patch_user(monkeypatch)
    update = FakeUpdate(user_id=960001)
    query = FakeQuery("split")
    update.callback_query = query
    context = FakeContext()

    state = _run(bot_module.button_handler(update, context))

    assert state == bot_module.WAITING_FOR_INPUT
    assert context.user_data["split"]["step"] == "amount"
    assert "Bill ka total" in query.edits[-1][0]


def test_split_flow_saves_own_share_and_friends_udhaar(monkeypatch):
    _patch_user(monkeypatch)
    saved = _patch_db_write(monkeypatch)
    context = FakeContext()
    context.user_data["split"] = {"step": "amount"}

    update = FakeUpdate("600", user_id=960002)
    state = _run(bot_module.handle_text(update, context))
    assert state == bot_module.WAITING_FOR_INPUT
    assert context.user_data["split"] == {"step": "people", "amount": 600.0}
    assert "Rahul, Amit" in update.message.replies[-1][0]

    update2 = FakeUpdate("Rahul, Amit", user_id=960002)
    state = _run(bot_module.handle_text(update2, context))
    assert state == bot_module.ConversationHandler.END
    assert "split" not in context.user_data

    assert len(saved) == 3
    own, rahul, amit = [data for _, data in saved]
    assert own["transaction_type"] == "expense" and own["amount"] == 200.0
    assert rahul["transaction_type"] == "lent" and rahul["person"] == "Rahul" and rahul["amount"] == 200.0
    assert amit["transaction_type"] == "lent" and amit["person"] == "Amit" and amit["amount"] == 200.0
    reply = update2.message.replies[-1][0]
    assert "₹600 ÷ 3 = ₹200" in reply
    assert "Rahul" in reply and "Amit" in reply


def test_split_rounding_keeps_total_exact(monkeypatch):
    _patch_user(monkeypatch)
    saved = _patch_db_write(monkeypatch)
    context = FakeContext()
    context.user_data["split"] = {"step": "people", "amount": 100.0}

    update = FakeUpdate("Rahul, Amit", user_id=960003)
    _run(bot_module.handle_text(update, context))

    amounts = [data["amount"] for _, data in saved]
    assert round(sum(amounts), 2) == 100.0


def test_split_rejects_bad_amount_and_cancel(monkeypatch):
    _patch_user(monkeypatch)
    context = FakeContext()
    context.user_data["split"] = {"step": "amount"}

    update = FakeUpdate("kal kuch", user_id=960004)
    state = _run(bot_module.handle_text(update, context))
    assert state == bot_module.WAITING_FOR_INPUT
    assert "amount samajh nahi aaya" in update.message.replies[-1][0]

    update2 = FakeUpdate("cancel", user_id=960004)
    state = _run(bot_module.handle_text(update2, context))
    assert state == bot_module.ConversationHandler.END
    assert "split" not in context.user_data
