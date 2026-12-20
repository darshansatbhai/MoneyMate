# Team & Contributions

**Project:** MoneyMate — an AI expense tracker that lives inside Telegram
**Department:** Computer Science and Applications (SCSA), Shreyarth University, Ahmedabad
**Academic Year:** 2026–2027
**Internal Guide:** —

---

## 1. Team

| Member | Enrollment No. | Role | Main files |
| --- | --- | --- | --- |
| Darshan Satbhai | 2402106047 | Bot core, webhook, deployment | `bot/bot.py`, `bot/webhook.py`, `bot/db.py`, `bot/Procfile` |
| Anant Bhavsar | 2402106004 | AI parser and testing | `bot/parser.py`, `bot/tests/test_parser.py` |
| Saumya Bansal | 2402106001 | Supabase data access | `bot/db.py` |
| Riya Koshti | 2402106013 | Docs, report and PPT | `docs/**` |

GitHub handles: Darshan — `darshansatbhai`. Baaki members apna handle
`CONTRIBUTORS.md` me add karein.

---

## 2. Who did what

**Darshan Satbhai — bot core**
- Telegram handlers: `/start`, `/report`, `/owed`, `/undo`, `/menu` aur normal text messages (voice/image input support nahi hai).
- FastAPI webhook `POST /telegram`, secret header check (`X-Telegram-Bot-Api-Secret-Token`), aur Supabase down ho to entry chup-chaap na khoye - storage status `/health` par dikhta hai.
- Supabase me user create/lookup, entries save karna aur Render par deploy.
- Bot replies ka wording aur inline "Undo" button.

**Anant Bhavsar — AI parser**
- Gemini ke liye system instruction likhna: 6 intents (expense, income, lent, borrowed, settle_paid, settle_received) aur category list.
- Pydantic schema (`ParsedTransaction`, `ParsedTransactionList`) se JSON validate karna, taaki galat output database me na jaye.
- Hinglish edge cases: "kal", "parso", "wapis diye", "se liye" jaise phrases ko resolve karna.
- 124 automated tests cover karna — parser, Hinglish engine, database, webhook, trip ledger, greetings aur statement renderer.

**Saumya Bansal — data access**
- Supabase me user rows ka access: create/lookup aur har user ka data alag rakhna.
- Transactions ka save/read: monthly summary, statement range queries aur udhaar balance.
- Har query sender ke `user_id` (ya group `chat_id`) par filter hoti hai, isliye ek user ka data doosre ko nahi dikhta.

**Riya Koshti — docs aur submission**
- `docs/` ke saare documents: PRD, SRS, architecture, use cases, schema, API, test plan.
- College format ke hisaab se project report (PDF) aur presentation (PPT) banana.

---

## 3. Work kis tarah banti rahi

Kaam modules me toda gaya, files me nahi — kyunki teen hisse parallel chal sakte the:

1. **Bot + database** ek hi banda sambhale, kyunki handler, DB aur deploy ek doosre se jude hue hain. Do log ek hi file par kaam karte to conflict hi hota.
2. **Parser alag** rakha, kyunki usme prompt aur test cases baar-baar badalte hain. Isse bot ka baaki code chhua bina parser improve ho paya.
3. **Data access alag**, kyunki wo sirf database schema par depend karta hai, bot ke code par nahi. Schema freeze hone ke baad kaam ek saath chala.
4. **Docs** alag, kyunki content ka kaam coding ke saath-saath chal sakta hai.

Har Saturday 30 minute ka sync: kya hua, kya atka, agle hafte kya. Decision wahi rakhe jo demo me dikh sake.

---

## 4. Weekly log

| Week | Kaam | Kisne |
| --- | --- | --- |
| 03–09 Aug 2026 | Idea freeze, PRD, Telegram bot skeleton, Supabase project | Riya, Darshan |
| 10–31 Aug 2026 | Handlers, DB schema (`users`, `transactions`), first working expense entry | Darshan |
| 01–07 Sep 2026 | Gemini parser, Pydantic schema, intent mapping, test cases | Anant |
| 08 Sep – 05 Oct 2026 | `/report`, `/owed`, udhaar and settlement logic | Darshan, Anant |
| 06–19 Oct 2026 | Data access layer aur Supabase queries | Saumya |
| 20 Oct – 16 Nov 2026 | Docs 01–08, RLS and deploy fixes | Riya, Saumya, Darshan |
| 17 Nov – 05 Dec 2026 | Testing pass, college format report, PPT, submission cleanup | Sab |

---

## 5. Contribution summary (report/PPT me table ke liye)

| Member | Approx. share | Kis cheez ka credit |
| --- | --- | --- |
| Darshan Satbhai | 30% | Bot core, webhook, deployment, database wiring |
| Anant Bhavsar | 25% | AI parser, validation, test cases |
| Saumya Bansal | 25% | Data access, Supabase queries |
| Riya Koshti | 20% | Documentation, report and PPT |

---

## 6. Repo me proof

- `git log` me har module ke commits (bot, parser, data access, docs) alag-alag dikhte hain.
- `CONTRIBUTORS.md` — naam, roll number, module, GitHub handle.
- `bot/tests/` — 124 tests (`test_parser.py`, `test_hinglish_engine.py`, `test_bot_handlers.py`, `test_db.py`, `test_statement.py`, `test_trip.py`, `test_greetings.py`, `test_webhook.py`), `pytest` se chalte hain (last run: 124 passed).
- Report aur PPT me yahi module split dikhaya gaya hai, taaki evaluator ko poochne par ek hi jawab mile.
