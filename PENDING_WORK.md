# MoneyMate — Pending Work List

> Updated: 2026-12-02. Section A (all 5 bugs) is fixed and verified with tests. Section B features are still pending.

## A. Bugs (from screenshot breakdown) — ✅ ALL FIXED (2026-12-02)

1. **Date vs Amount Parsing Bug (Main Issue)** — ✅ FIXED
   - Input: `"30 november Ko 2565 Bill hua Papa louise me.. and 29 november ko 1130 bill hua BaghOne Restourant Me !"`
   - Fix: `bot/hinglish_engine.py` now recognises explicit dates (`30 november`, `29 nov ko`, `november 30`, `1st ko`, `2nd ko`), trailing years (`30 november 2025`, `november 30, 2025`) and numeric dates (`30/11`, `30-11-2025`, `2025-11-30`), then removes them before amount extraction. Result verified: ₹2565 saved on 30 Nov and ₹1130 saved on 29 Nov (not ₹30/₹29 on today). `bot/parser.py` AI prompt also got a DATE vs AMOUNT rule + example so Gemini does the same.
   - A 4-digit trailing number is treated as a year only when it looks like one (19xx/20xx), so `"30 november 2565 bill"` keeps 2565 as the amount.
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
   - The empty "Pichla mahina (November)" result happened because November entries were stored with a 01 Dec timestamp. With correct parsed dates they now fall inside the November range. Verified `prev_month` range resolves to `2026-11-01 … 2026-11-30` and date-range queries filter on `created_at`, which now receives the parsed date. Added a regression test proving a 30 Nov entry is inside `prev_month` and outside the current month.

**Verification:** `cd bot && python -m pytest tests -q` → **43 passed** (33 existing + 10 new regression tests for explicit/numeric/comma-year dates, two-digit years, the Gemini date-amount guard and prev_month), plus `py_compile` on the changed Python files. No live Telegram run was done, so the bot UI itself was not visually re-checked.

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
