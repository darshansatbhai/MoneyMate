# MoneyMate — Codebase Map

Ye file poore project ka naksha hai: **kaunsi file kahan hai aur kya karti hai**.
Naya banda (ya teacher) sirf ye ek page padh ke project samajh sakta hai.
Har source file ke top par bhi 2–4 line ka Hinglish header hai, to file kholte hi
pata chal jata hai wo kis kaam ki hai.

---

## 30 second me project

MoneyMate ek Telegram bot hai jo chat se paisa track karta hai.

```
User ka message (Telegram)
      ↓
bot/webhook.py          → server chalu rakhta hai, /health deta hai
      ↓
bot/bot.py              → message handler, commands, replies
      ↓
bot/parser.py           → Gemini AI se text ko transaction banata hai
      ↓ (AI fail ho to)
bot/hinglish_engine.py  → rule-based fallback parser
      ↓
bot/db.py               → Supabase me save / read
      ↓
Postgres (Supabase)     → asli data (users + transactions)
```

---

## Folder by folder

| Folder | Kya hai | Kahan deploy hota hai |
|---|---|---|
| `bot/` | Telegram bot ka poora backend (Python) | Render (Docker) |
| `docs/` | College documents: PRD, SRS, architecture, test plan, report ke sources | Sirf GitHub |
| `References_docs/` | Report PDF/PPT aur college format ke reference files (git me nahi jaate) | Local only |
| `_unused/` | Purani/duplicate files jinhe sirf delete karna hai (gitignored) | Nowhere |

---

## 1. `bot/` — Telegram backend

Padhne ka order: `webhook.py` → `bot.py` → `parser.py` → `db.py`.

| File | Kaam |
|---|---|
| `webhook.py` | **Production entry point.** FastAPI app: `POST /telegram` (Telegram update) aur `GET /health` (deploy commit + DB status). Render isi ko chalata hai. |
| `bot.py` | Bot ka dimaag: saare handlers aur commands — `/start`, `/menu`, `/report`, `/statement`, `/owed`, `/undo`. Local pe `python bot.py` isse polling chalti hai. |
| `parser.py` | AI layer: text → `ParsedTransaction` list (Gemini 2.5 Flash + Pydantic schema). Fail hone par fallback. |
| `hinglish_engine.py` | Rule-based parser (bina AI): Hindi numbers, split bill, discount, udhaar. Ye offline fallback hai. |
| `db.py` | Database ka ek hi darwaza: `upsert_user`, `save_transaction`, summaries, udhaar list, `storage_status()`. Supabase + SQLite fallback yahin handle hota hai. |
| `statement_service.py` | `/statement` ka PNG card: data → HTML template → Playwright screenshot. |
| `moneymate_statement_template.html` | Statement card ka design (fonts base64 me embedded). |
| `seed_demo_data.py` | Local SQLite me demo entries daalta hai (sirf development). |
| `test_render_statement.py` | Manual visual test: statement ke PNG `preview/` me banata hai. |
| `tests/` | Pytest suite: `test_parser.py`, `test_hinglish_engine.py`, `test_statement.py`. Chalane ke liye `cd bot && pytest tests -q`. |
| `scripts/` | Ek-baar chalne wali helper scripts: `check_schema.py` (tables check), `get_token.py` (user ka private token), `seed_dummy_data.py` (Supabase me test data). |
| `requirements.txt` | Python dependencies. |
| `.env.example` | Env variables ka template (asli `.env` git me nahi jata). |
| `Dockerfile` | Bot-only image (Render root wala use karta hai). |
| `Procfile` | Start command ka backup. |

---

## 2. `docs/` — College documents

| File | Kya hai |
|---|---|
| `00_Team_and_Contributions.md` | Kaun kis module par kaam kiya. |
| `01_PRD_...` | Product requirements — kya banana hai aur kyun. |
| `02_SRS_...` | Software requirements — functional/non-functional. |
| `03_System_Architecture.md` | Architecture diagram + components. |
| `04_Use_Cases_and_Flows.md` | Use cases aur user flows. |
| `05_Database_Schema_and_Storage.md` | Tables (`users`, `transactions`) aur storage. |
| `06_API_and_Integrations.md` | Telegram, Gemini, Supabase integrations. |
| `07_Test_Plan_and_QA.md` | Test cases aur QA plan. |
| `08_Project_Report_and_Conclusion.md` | Report ka content + conclusion. |
| `09_AI_Usage_and_Credits.md` | AI tools ka use aur credits. |
| `screenshots/` | Bot ke screenshots jo docs me use hote hain. |

---

## 3. Root files

| File | Kaam |
|---|---|
| `README.md` | Project ka public face: features, setup, links. |
| `PROJECT_MAP.md` | Yahi file — file-by-file naksha. |
| `CONTRIBUTORS.md` | Team aur module split. |
| `LICENSE` | MIT. |
| `Dockerfile` | Render ka production image (Playwright + bot code). |
| `render.yaml` | Render service ki settings (health check, env vars). |
| `.gitignore` | Secrets, build output, report/PPT aur `_unused/` ko git se bahar rakhta hai. |

---

## 4. "Mujhe ye badalna hai" — kaunsi file kholun?

| Kaam | File |
|---|---|
| Bot ka reply/text badalna | `bot/bot.py` |
| Naya command add karna | `bot/bot.py` (handler) + `get_application()` me register |
| Text galat parse ho raha hai | `bot/parser.py` ya `bot/hinglish_engine.py` (+ `bot/tests/`) |
| DB me kuch save/read karna | `bot/db.py` |
| Statement card ka design | `bot/moneymate_statement_template.html` |
| Deploy settings | `render.yaml` / `Dockerfile` |
| Report/PPT ke sources | `References_docs/` (git me nahi jaate) |

---

## 5. Chalaane ke commands

```bash
# Bot (local, polling mode)
cd bot
pip install -r requirements.txt
python bot.py

# Tests
cd bot && pytest tests -q

```

Production: `main` branch par push karte hi Render bot ko khud
deploy kar deta hai. Bot ka deploy confirm karne ke liye
`https://moneymate-fw7n.onrender.com/health` khol lo — usme commit aur DB status
dikhta hai.

---

## 6. Code likhne ke rules (jo poore project me follow hote hain)

1. **Har file ke top par header** — 2–4 line: ye file kya karti hai, kahan se call hoti hai.
2. Comments **"kya" se zyada "kyun"** batate hain (jaise "cache off kyun hai").
3. **Secrets sirf `.env` me** — code, README ya chat me kabhi nahi.
4. Ek hi kaam ki ek hi jagah: DB sirf `db.py`, parsing sirf `parser.py`/`hinglish_engine.py`.
5. Naya behaviour add karo to uska test `bot/tests/` me daalo.
