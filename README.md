<div align="center">

<img src="bot/logo-512.png" alt="MoneyMate logo" width="120" />

</div>

<h1 align="center">MoneyMate</h1>

<p align="center">
  <b>A text-only AI Telegram bot that tracks expenses, income and Udhaar from the way you actually chat.</b>
</p>

<p align="center">
  <a href="https://github.com/darshansatbhai/MoneyMate/releases/tag/v1.0.0"><img src="https://img.shields.io/badge/release-v1.0.0-blue?style=flat" alt="release" /></a>
  <a href="https://github.com/darshansatbhai/MoneyMate/stargazers"><img src="https://img.shields.io/github/stars/darshansatbhai/MoneyMate?style=flat&label=stars&color=yellow" alt="stars" /></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-MIT-green?style=flat" alt="license" /></a>
  <a href="https://moneymate-website.vercel.app"><img src="https://img.shields.io/badge/website-live-brightgreen?style=flat" alt="website" /></a>
</p>

<p align="center">
  <a href="https://t.me/HeyMoneyMate_bot"><img src="https://img.shields.io/badge/OPEN_BOT-TELEGRAM-2CA5E0?style=for-the-badge&logo=telegram&logoColor=white" alt="Open the bot on Telegram" /></a>
  <a href="https://moneymate-website.vercel.app"><img src="https://img.shields.io/badge/LIVE_SITE-VERCEL-000000?style=for-the-badge&logo=vercel&logoColor=white" alt="Open the landing site" /></a>
</p>

---

## Quick links

Everything in one place, so nobody has to hunt through folders.

| What | Link |
| --- | --- |
| Telegram bot | <https://t.me/HeyMoneyMate_bot> |
| Landing page | <https://moneymate-website.vercel.app> |
| Documentation page | <https://moneymate-website.vercel.app/pages/Documentation.html> |
| FAQ | <https://moneymate-website.vercel.app/pages/FAQ.html> |
| Privacy | <https://moneymate-website.vercel.app/pages/Privacy.html> |
| Terms | <https://moneymate-website.vercel.app/pages/Terms.html> |
| Latest release | <https://github.com/darshansatbhai/MoneyMate/releases/tag/v1.0.0> |
| Codebase map (kaunsi file kya karti hai) | [`PROJECT_MAP.md`](PROJECT_MAP.md) — Hinglish me file-by-file naksha |
| Bot source | [`bot/`](bot/) — `bot.py`, `parser.py`, `db.py`, `statement_service.py`, `webhook.py` |
| Website source | [`dashboard/`](dashboard/) — Next.js app + `public/` landing pages |
| Project documents | [`docs/`](docs/) — PRD, SRS, architecture, use cases, schema, API, test plan |
| Report figures and bot screenshots | [`docs/screenshots/`](docs/screenshots/) |
| Team and module split | [`CONTRIBUTORS.md`](CONTRIBUTORS.md) |
| License | [`LICENSE`](LICENSE) — MIT |

---

## Overview

MoneyMate lives inside Telegram. There is no app to install, no form to fill and no
password to remember — the first message creates the account. Send `chai 20` or
`Rahul ko 500 diye` and a language model turns that sentence into a structured
transaction with the right type, amount, category, person and date.

A month later the bot can answer `/report` with the month's totals and top
categories, or render any date range as a **statement card** that looks like a
bank statement and can be pulled out again as a full size document.

Input is plain text only: the bot does not read voice notes, photos or PDFs.

**Project type:** application code — a Python Telegram bot (`bot/` — FastAPI +
python-telegram-bot + Gemini + Supabase) plus a Next.js web app (`dashboard/`).
This repository is **not** infrastructure / IaC. The only deployment files are
`Dockerfile` and `render.yaml`, used to host the bot itself.

<div align="center">

<img src="docs/screenshots/bot-chat-flow.png" alt="MoneyMate bot chat flow" width="720" />

<sub>One real session: profile, capabilities, <code>/start</code> welcome, two entries from one message, range picker, statement card, full statement document.</sub>

</div>

---

## Features

- **Text-only entry** — every transaction comes from a normal chat message in Hindi, Hinglish or English.
- **AI parsing** — Gemini 2.5 Flash returns a validated JSON object (type, amount, category, person, note, date) through a Pydantic schema.
- **Natural replies** — messages that are not expenses (chit-chat, questions) get a short Hinglish answer (max 3 lines) from the same Gemini key instead of a red error. Only a real question like "is mahine kitna kharch hua?" opens the statement; a plain "kharch hua" does not.
- **Group trip ledger** — bot ko group me add karo, wahan likha har kharcha `chat_id` ke saath save hota hai; `/trip` se total, kisne kitna diya aur equal-split settle-up milta hai.
- **Daily greetings** — good morning/afternoon/evening/night IST ke hisaab se, din me ek baar per user (GitHub Actions cron `/greet` ko hit karta hai). `/stop` se band, `/resume` se chalu.
- **Reactions** — a saved entry gets a Telegram reaction (👍 expense, 🎉 income, 🤝 udhaar, 🔄 transfer), and if Telegram rejects the reaction the entry is still saved.
- **Multiple entries in one message** — `1st ko 100 ka petrol, 2nd ko 200 ki coffee` becomes two rows.
- **Udhaar ledger** — `lent`, `borrowed`, `settle_paid` and `settle_received` with a per-person balance shown by `/owed`.
- **Monthly summary** — `/report` returns the month's spend and the top categories.
- **Statement card** — `/statement` renders today / this week / this month / previous month as an HTML template screenshotted by Playwright into a high-resolution PNG, plus an "Original Document" option that sends the same statement at full size.
- **Safe edits** — `/undo` soft-deletes the last entry, so nothing is lost from the database.

### Bot commands

| Command | Purpose |
| --- | --- |
| `/start` | Create the account and show the main keyboard |
| `/menu` | Buttons for the common actions |
| `/owed` | Udhaar balances, person by person |
| `/report` | This month's summary |
| `/statement` | Statement card for a date range |
| `/hisab` | Full history summary |
| `/undo` | Remove the last entry |

---

## Architecture

```
Telegram App ──► FastAPI webhook (Python) ──► Gemini 2.5 Flash (parse)
                        │                            │
                        │                     Pydantic validation
                        ▼
                  Supabase PostgreSQL  ◄── soft delete + udhaar queries
                        │
                        ▼
          Playwright renders the statement HTML template
                        │
                        ▼
        statement card PNG  +  full-size statement PNG  ──► Telegram
```

Secrets stay on the server: the Telegram token, the Gemini key and the Supabase
service key are environment variables and never reach a browser or the chat.

---

## Repository layout

```
MoneyMate/
├── bot/                        Python backend
│   ├── bot.py                  Bot entry point, commands and statement flow
│   ├── parser.py               AI transaction parser (Gemini + Pydantic)
│   ├── hinglish_engine.py      Rule-based fallback for Hinglish amounts and dates
│   ├── db.py                   Supabase queries (users, transactions, udhaar)
│   ├── statement_service.py    HTML → PNG statement rendering
│   ├── moneymate_statement_template.html
│   ├── webhook.py              FastAPI webhook + /health
│   ├── scripts/                Manual DB helpers
│   ├── tests/                  Parser tests
│   └── .env.example            Environment template
├── dashboard/                  Next.js 16 app: landing site + token page
│   ├── src/app/                `/` landing, `/d/[token]` view, `/api/d/[token]`
│   ├── public/                 Landing pages, assets and documentation pages
│   └── vercel.json             Security headers and caching
├── docs/                       College documentation and bot screenshots
├── preview/                    Generated statement previews (git-ignored)
├── Dockerfile                  Playwright image with Devanagari fonts
├── render.yaml                 Render service definition
└── README.md
```

---

## Tech stack

| Layer | Technology |
| --- | --- |
| Bot backend | Python 3.12, FastAPI, python-telegram-bot 21, Uvicorn |
| AI parsing | Google Gemini 2.5 Flash (`google-genai`), Pydantic schema |
| Database | Supabase (PostgreSQL), soft delete via `deleted_at` |
| Statement | Plain HTML/CSS template + Playwright (Chromium → PNG) |
| Web app | Next.js 16 (App Router), React 19, TypeScript, Tailwind CSS 4 |
| Hosting | Render (bot, Docker), Vercel (landing site) |

---

## Getting started (fresh clone)

**Prerequisites:** Python 3.12, Node.js 22 (or 20.9+), a Telegram bot token from
[@BotFather](https://t.me/BotFather), a Gemini API key and a Supabase project with
the `transactions` table (including the `deleted_at timestamptz` column).

### 1. Bot backend

```bash
cd bot
python -m venv .venv
source .venv/bin/activate         # Windows: .venv\Scripts\activate
pip install -r requirements.txt
playwright install chromium
cp .env.example .env              # then fill in real values
uvicorn webhook:app --reload --port 8000
```

For local polling without a public webhook, run `python bot.py`.

### 2. Landing site / token page

```bash
cd dashboard
cp .env.example .env.local        # then fill in real values
npm ci
npm run dev
```

Open <http://localhost:3000>.

### 3. Tests and lint

```bash
cd bot
pip install -r requirements-dev.txt
pytest                 # test suite
ruff check .           # lint
pytest --cov           # coverage (threshold 50%, see pyproject.toml)
```

The suite never calls Telegram, Gemini or Supabase. `tests/conftest.py` sets dummy
env values, `test_parser.py` patches `parser_module.client`, and `test_db.py`
replaces `db.supabase` with a fake client, so no API key is needed to run the tests.
`bot.py` handlers and `webhook.py` routes are covered with fake Telegram/HTTP
objects (`test_bot_handlers.py`, `test_webhook.py`).

For the dashboard: `cd dashboard && npm run lint && npm run build`.

GitHub Actions runs the same commands on every push to `main` and every pull
request (`.github/workflows/ci.yml`).

---

## Configuration

Documented in `bot/.env.example` and `dashboard/.env.example`. Real values are
never committed (`.gitignore` ignores every `.env` file, including `.env.local`).

| Variable | Used by | Purpose |
| --- | --- | --- |
| `TELEGRAM_BOT_TOKEN` | bot | Bot authentication |
| `GEMINI_API_KEY` | bot | AI transaction parsing **and** chat replies — one key is enough |
| `SUPABASE_URL` | bot, dashboard (server) | Supabase project URL |
| `SUPABASE_SERVICE_KEY` | bot, dashboard (server) | Server-side DB access (never expose) |
| `WEBHOOK_URL` | bot (production) | Public `/telegram` URL; empty means polling mode |
| `WEBHOOK_SECRET` | bot (production) | Secret Telegram must send with each update (else 403) |
| `RENDER_GIT_COMMIT` | bot (production) | Set by Render; shown by `/health` |
| `GREET_SECRET` | bot (production), Actions | `/greet` ka header secret (na ho to `WEBHOOK_SECRET` use hota hai) |
| `NEXT_PUBLIC_SUPABASE_URL` | dashboard (browser) | Supabase URL used by the client |
| `NEXT_PUBLIC_SUPABASE_ANON_KEY` | dashboard (browser) | Anon key for the client (RLS applies) |

---

## Deployment

- **Bot (Render):** `render.yaml` builds the `Dockerfile` (Playwright image with
  Devanagari fonts). Set `TELEGRAM_BOT_TOKEN`, `GEMINI_API_KEY`, `SUPABASE_URL`,
  `SUPABASE_SERVICE_KEY` and `WEBHOOK_URL`, then point the Telegram webhook at
  `https://<service>/telegram`.
- **Landing site (Vercel):** project root `dashboard`, with `SUPABASE_URL` and
  `SUPABASE_SERVICE_KEY` as environment variables.

---

## Documentation

| Document | Contents |
| --- | --- |
| [`docs/00_Team_and_Contributions.md`](docs/00_Team_and_Contributions.md) | Team, roles and module ownership |
| [`docs/01_PRD_Product_Requirements_Document.md`](docs/01_PRD_Product_Requirements_Document.md) | Problem, users and scope |
| [`docs/02_SRS_Software_Requirements_Specification.md`](docs/02_SRS_Software_Requirements_Specification.md) | Functional and non-functional requirements |
| [`docs/03_System_Architecture.md`](docs/03_System_Architecture.md) | Architecture, DFD and data flow |
| [`docs/04_Use_Cases_and_Flows.md`](docs/04_Use_Cases_and_Flows.md) | Use cases and conversation flows |
| [`docs/05_Database_Schema_and_Storage.md`](docs/05_Database_Schema_and_Storage.md) | Tables, columns and constraints |
| [`docs/06_API_and_Integrations.md`](docs/06_API_and_Integrations.md) | Telegram, Gemini and Supabase integration |
| [`docs/07_Test_Plan_and_QA.md`](docs/07_Test_Plan_and_QA.md) | Test cases and results |
| [`docs/08_Project_Report_and_Conclusion.md`](docs/08_Project_Report_and_Conclusion.md) | Report summary and future scope |
| [`docs/09_AI_Usage_and_Credits.md`](docs/09_AI_Usage_and_Credits.md) | Where AI assistance was used |

---

## Scope and limitations

- Input is text only — no voice notes, no receipt photos, no PDF uploads.
- The statement is shared as an image; a PDF export is a future enhancement.
- A token-based web view (`/d/<token>`) exists in `dashboard/` for development and
  demonstration; the statement card inside the chat is the primary report.

---

## Team

**College project** — IMSC (CA & IT), Department of Computer Science and
Applications (SCSA), Shreyarth University, Ahmedabad (2026–2027).

| Name | Enrollment No. | Module |
| --- | --- | --- |
| Darshan Satbhai | 2402106047 | Bot core, webhook, deployment |
| Anant Bhavsar | 2402106004 | AI parser and test cases |
| Saumya Bansal | 2402106001 | Dashboard and data access |
| Riya Koshti | 2402106013 | Landing site, docs, report and PPT |

Full split: [`CONTRIBUTORS.md`](CONTRIBUTORS.md) ·
[`docs/00_Team_and_Contributions.md`](docs/00_Team_and_Contributions.md)

---

<p align="center">
  <sub>MoneyMate — log money just by chatting.</sub>
</p>
