# MoneyMate — Pending Work List

> Updated: 2026-12-02. Section A (all 5 bugs) is fixed and verified with tests. Section B features are still pending.

## A. Bugs (from screenshot breakdown) — ✅ ALL FIXED (2026-12-02)

1. **Date vs Amount Parsing Bug (Main Issue)** — ✅ FIXED
   - Input: `"30 november Ko 2565 Bill hua Papa louise me.. and 29 november ko 1130 bill hua BaghOne Restourant Me !"`
   - Fix: `bot/hinglish_engine.py` now recognises explicit dates (`30 november`, `29 nov ko`, `november 30`, `1st ko`, `2nd ko`), trailing years (`30 november 2025`, `november 30, 2025`) and numeric dates (`30/11`, `30-11-2025`, `2025-11-30`), then removes them before amount extraction. Result verified: ₹2565 saved on 30 Nov and ₹1130 saved on 29 Nov (not ₹30/₹29 on today). `bot/parser.py` AI prompt also got a DATE vs AMOUNT rule + example so Gemini does the same.
   - A 4-digit trailing number is treated as a year only when it looks like one (19xx/20xx), so `"30 november 2565 bill"` keeps 2565 as the amount.
   - The Gemini guard is **per entry**: if only one entry's amount looks like a date number, just that entry is repaired and every other AI entry is kept (earlier the whole list was replaced, which could lose a second entry).
   - `50-50`, `30-70`, `1/2 kilogram` and `1/3rd share` are no longer treated as dates, so a real ₹50 amount can't be mistaken for one.
   - `bot/parser.py` now guards the Gemini result: if the AI puts a number that belongs to an explicit date into `amount` (`explicit_date_numbers`), the rule-based parser takes over, so a bad AI result can no longer save ₹30 instead of ₹2565.
   - Two-digit years are expanded correctly: `30/11/99` → 1999 (not 2099), `30/11/25` → 2025.
   - Also removed the stray "saved" word from the reply line.

2. **Raw HTML Tags Rendering Bug** — ✅ FIXED
   - Added `parse_mode="HTML"` to the "no amount found" reply, the generic error reply, and the Undo / Who Owes button replies in `bot/bot.py`.
   - User-derived text in those HTML replies is now `html.escape`d, so notes like "H&M" cannot make Telegram reject the message.

3. **`/help` Command No Response** — ✅ FIXED
   - Added `help_command` in `bot/bot.py` and registered `CommandHandler("help", ...)` in both entry points and fallbacks.

4. **Inline Button Text Truncation (UI Bug)** — ✅ FIXED
   - Post-save keyboard is now two rows (`↩️ Undo` + `📊 Report` on row 1, `📜 Statement` on row 2) so "Monthly Report" no longer gets cut.

5. **Empty Range / Report Issue** — ✅ FIXED (as a consequence of #1)
   - **Real root cause (live DB, 2026-12-02):** the production `transactions` table never had a `deleted_at` column. Every statement/report/owed query filtered on `deleted_at IS NULL`, so Supabase answered `42703: column transactions.deleted_at does not exist`, the code silently fell back to the throwaway SQLite file, and every range said "koi entry nahi mili". `bot/db.py` now probes the column (5 min cache) and skips the filter when missing, Undo refuses instead of hard-deleting, and a failed Supabase read shows the storage error instead of "no entries" (tests: `bot/tests/test_db.py`).
     - **One-time SQL step — Supabase → SQL Editor:**
       ```sql
       alter table public.transactions
         add column if not exists deleted_at timestamptz;
       ```
       Verify: `select id, created_at, deleted_at from public.transactions order by created_at desc limit 3;`
       Reads work even without it, but Undo needs this column (soft delete). Safe to run again — `if not exists` makes it a no-op.
   - The empty "Pichla mahina (November)" result happened because November entries were stored with a 01 Dec timestamp. With correct parsed dates they now fall inside the November range. Verified `prev_month` range resolves to `2026-11-01 … 2026-11-30` and date-range queries filter on `created_at`, which now receives the parsed date. Added a regression test proving a 30 Nov entry is inside `prev_month` and outside the current month.

**Verification:** `cd bot && python -m pytest tests -q` → **51 passed** (regression tests for explicit/numeric/comma-year dates, two-digit years, the per-entry Gemini guard, non-date slashed numbers, the missing `deleted_at` column, Undo safety and read failures), plus `py_compile` on the changed Python files. No live Telegram run was done, so the bot UI itself was not visually re-checked.

## Review notes (fresh-eyes pass)
- Fixed during review: the comma in `november 30, 2025` used to split the message into two transactions; the comma is now normalised away before splitting.
- Fixed during review: Undo / Who Owes replies use HTML mode, so user text is now escaped (`html.escape`) to avoid Telegram "can't parse entities" errors.
- Pre-existing and left untouched (not part of the 5 bugs): `1/2 kg aata 50` still reads the amount as ₹1 (fraction quantity handling); the note for `2 litre petrol` repeats "litre"; misspelled "Restourant" falls back to Bills because the "bill" keyword matches first.

## B. Pending features (user-proposed, for later discussion)
From user's feature wishlist:

1. Budgets with alerts — monthly/category limits (e.g. "Food budget ₹5,000"), Telegram nudge when close to limit. **Best first feature** per user (fits existing categories, reports, Telegram notifications).
2. Recurring expenses & bill reminders — rent, subscriptions, loan payments; reminders before due.
3. Correct/edit a transaction — confirm uncertain AI-parsed entries or fix later (beyond /undo).
4. Spending insights — week-over-week comparisons, top spending changes, unusual-spend alerts in /report or dashboard.
5. Group expense settlement — extend split detection into shared trip ledger; who owes whom.
6. (Enhancement) Send dashboard PDF directly in Telegram (PDF export already exists on dashboard).

## Notes
- PDF export already available from dashboard; Telegram PDF send is an enhancement, not new feature.
- User will discuss feature priority before starting Section B.

---

## Section C — Repo hygiene (done, 2026-12-02)

Review feedback (Aribase score 32/F) ke against jo safe infra kaam hua:

- `bot/requirements.txt` ab **pinned** hai (python-telegram-bot 22.8, supabase 2.34.1,
  google-genai 2.28.0, fastapi, uvicorn, playwright, pydantic, tzdata). Purane `>=`
  ranges me httpx conflict tha (PTB 21.4 -> httpx 0.27, google-genai -> >=0.28.1,
  supabase 2.7.4 -> <0.28), isliye fresh install hi fail hota tha.
- `bot/requirements-dev.txt`: pytest 9.2.0, pytest-cov 7.1.0, ruff 0.17.6.
- `bot/pyproject.toml`: ruff (E/F/I), pytest `testpaths`, coverage floor 50%
  (abhi 67.5%).
- `bot/tests/conftest.py`: dummy env values, isliye tests bina kisi key ke chalte hain.
- Naye tests: `test_bot_handlers.py` (17) aur `test_webhook.py` (5) — sab mocked.
  Suite ab **77 tests**.
- CI: `.github/workflows/ci.yml` (push to main + har PR) — bot: ruff + pytest --cov;
  dashboard: `npm ci` + lint + build (dummy env values).
- `.env.example` dono jagah complete: bot me WEBHOOK_URL/WEBHOOK_SECRET bhi,
  dashboard me server-side SUPABASE_URL/SERVICE_KEY bhi.
- README me "Project type" line (Python bot + Next.js app, infra nahi) aur
  "Getting started (fresh clone)" + tests section.
- Dashboard ke 11 ESLint errors behaviour-safe theek kiye (JSX try/catch se bahar,
  `any` -> typed shapes, targeted hook disable). Warnings 5 bachi hain (img/exhaustive-deps).

**Baaki (aapke liye):** git history me purana Telegram token milega (`bot/.env`,
commits `503e89b`, `ec9e0fa`) — @BotFather se token revoke karke naya lagao.
History rewrite (BFG/filter-repo + force push) destructive hai, isliye nahi kiya.

---

## Section D — Human-style replies (done, 2026-12-07)

- `parser.py`: naya `generate_chat_reply()` (same `GEMINI_API_KEY`, `gemini-2.5-flash`,
  short Hinglish persona, max 160 tokens). AI fail/quota par `None` -> bot ka apna
  template chalta hai, bot kabhi chup nahi rehta.
- `bot.py`: jab message me koi transaction na mile to ❌ ki jagah AI ka jawab (ya
  friendly fallback). Greeting ab fuzzy (`kaise ho yaar`, `kya haal bhai` bhi), aur
  "kitna kharch hua / kharch hua / kitna bacha" seedha statement kholta hai.
- Confirmation line insaan jaisi: `₹20 Food — note kar liya · 🕒 ...`; multi-entry
  header `2 entries note kar li:`.
- Cost: extra Gemini call sirf **non-expense** message par (transaction wale message
  par wahi ek parsing call). Ek hi key parsing + chat dono ke liye.
- Tests: 84 (bot handlers 21 + webhook 5 + parser chat tests 3 + baaki existing).
  Chat reply tests mock hain, network call nahi hoti.

---

## Section E — Reply tuning + reactions (done, 2026-12-07)

- AI chat reply hard limit: max **3 lines / ~300 chars** (`_limit_reply_lines`), prompt me bhi
  likha hai. Lamba lecture nahi aayega.
- Statement sirf **sawaal** par khulta hai (`_is_statement_request`): money word + (`?` ya
  kitna/hisaab/dikhao/batao/statement). `"aaj bahut kharch hua"` ab chat reply hai,
  `"is mahine ka kharcha?"` statement. Digits wale message kabhi statement nahi kholte.
- Saved entry par Telegram **reaction** (`_react_to_saved`): 👍 expense, 🎉 income, 🤝 udhaar,
  ✅ settle, 🔄 transfer, 📈 investment. Reaction fail ho to chupchaap ignore — saving nahi rukti.
  Note: private chat me har jagah chalta hai; group me bot ko permission chahiye.
- Tests: **90 passed**, coverage 69%.

---

## Section F — Group trip ledger + daily greetings (done, 2026-12-07)

**Required SQL (Supabase -> SQL Editor, ek hi baar):**

```sql
alter table public.transactions add column if not exists chat_id text;
alter table public.users add column if not exists last_greeting date;
alter table public.users add column if not exists greetings_enabled boolean not null default true;
```

- `db.has_column()` generic probe (5 min cache) — columns na hone par bhi bot chalta hai:
  group entries bina `chat_id` save hoti hain, `/trip` "ledger khaali" dikhata hai,
  `/greet` 0 sent return karta hai.
- `bot/trip.py`: equal-split settle-up + Telegram HTML summary. Bot group me `chat_id`
  save karta hai aur `/trip` se total / kisne kitna diya / kaun kisko kitna de dikhata hai.
- `bot/greetings.py`: IST slots (morning 7-11, afternoon 12-16, evening 17-20,
  night 21-23), din me ek greeting per user (`users.last_greeting`), blocked users
  skip, `/stop` + `/resume`.
- `POST /greet` (`webhook.py`) — `X-Greet-Secret` header, `GREET_SECRET` ya
  `WEBHOOK_SECRET` se match; `application` ready na ho to 503.
- `.github/workflows/greetings.yml` — har 30 min cron + manual dispatch.
- Tests: **112 total**, ruff clean.

