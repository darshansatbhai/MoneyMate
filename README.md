# MoneyMate 💸

An AI-powered Telegram bot that tracks money just by chatting. Send a line like
`chai 20` or `Rahul ko 500 diye dinner ke liye` and the bot saves it as a
transaction with the correct date, type, category and person — income, expenses
and Udhaar (money lent or borrowed) all in one place.

**College project** — B.Tech 3rd Year, Department of Computer Science and
Applications (SCSA), Shreyarth University, Ahmedabad (2026–2027).

| Name | Enrollment No. | Module |
| --- | --- | --- |
| Darshan Satbhai | 2402106047 | Bot core, webhook, deployment |
| Anant Bhavsar | 2402106004 | AI parser and test cases |
| Saumya Bansal | 2402106001 | Dashboard and data access |
| Riya Koshti | 2402106013 | Landing site, docs, report and PPT |

Full module split: [`CONTRIBUTORS.md`](CONTRIBUTORS.md) and
[`docs/00_Team_and_Contributions.md`](docs/00_Team_and_Contributions.md).

- **Bot:** <https://t.me/HeyMoneyMate_bot>
- **Landing site:** <https://moneymate-website.vercel.app>

---

## What it does

- **Text-only entry** — every transaction is created from a normal chat message
  (Hindi, Hinglish or English). The bot accepts text only: voice notes, photos
  and PDFs are not supported input.
- **AI parsing** — Gemini 2.5 Flash turns free-form text into a structured
  transaction (type, amount, category, person, note, date) validated by a
  Pydantic schema.
- **Multiple entries in one message** — `1st ko 100 ka petrol, 2nd ko 200 ki
  coffee` is split into two transactions.
- **Udhaar tracking** — `lent`, `borrowed`, `settle_paid` and `settle_received`
  with a per-person balance.
- **Monthly summary** — `/report` shows the month's total spend and the top
  categories.
- **Statement** — `/statement` renders the chosen range (today / week / month /
  previous month) as a statement card, and can send the same document at full
  size. The statement is an HTML template rendered with Playwright into a
  high-resolution PNG — not a PDF.
- **Safe edits** — `/undo` soft-deletes the last entry (`deleted_at`), so nothing
  is lost from the database.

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

## Architecture at a glance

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

Secrets stay on the server: the Telegram token, Gemini key and the Supabase
service key live in environment variables and are never committed or sent to a
browser.

## Repository layout

```
MoneyMate/
├── bot/                        Python backend
│   ├── bot.py                  Bot entry point, commands and statement flow
│   ├── parser.py               AI transaction parser (Gemini + Pydantic)
│   ├── hinglish_engine.py      Rule-based fallback for Hinglish amounts/dates
│   ├── db.py                   Supabase queries (users, transactions, udhaar)
│   ├── statement_service.py    HTML → PNG statement rendering
│   ├── moneymate_statement_template.html
│   ├── webhook.py              FastAPI webhook + /health
│   ├── scripts/                Manual DB helpers
│   ├── tests/                  Parser tests
│   ├── requirements.txt
│   ├── Procfile                Process definition for deployment
│   └── .env.example            Environment template (copy to .env)
├── dashboard/                  Next.js 16 app: landing site + token page
│   ├── src/app/                `/` landing, `/d/[token]` view, `/api/d/[token]`
│   ├── public/                 Static landing site, pages and assets
│   ├── next.config.ts          Rewrite `/` → `/landing.html`
│   └── vercel.json             Security headers + caching
├── docs/                       College documentation (see below)
├── preview/                    Generated statement previews (ignored by git)
├── Dockerfile                  Playwright + fonts + bot image
├── render.yaml                 Render service definition
└── README.md
```

## Tech stack

| Layer | Technology |
| --- | --- |
| Bot backend | Python 3.12, FastAPI, python-telegram-bot 21, Uvicorn |
| AI parsing | Google Gemini 2.5 Flash (`google-genai`), Pydantic schema |
| Database | Supabase (PostgreSQL), soft delete via `deleted_at` |
| Statement | Plain HTML/CSS template + Playwright (Chromium → PNG) |
| Web app | Next.js 16 (App Router), React 19, TypeScript, Tailwind CSS 4 |
| Hosting | Render (bot, Docker), Vercel (landing site) |

## Local setup

### 1. Bot backend

```bash
cd bot
python -m venv .venv
source .venv/Scripts/activate     # Windows: .venv\Scripts\activate
pip install -r requirements.txt
playwright install chromium
cp .env.example .env              # then fill in real values
uvicorn webhook:app --reload --port 8000
```

For local polling without a public webhook, run `python bot.py`.

### 2. Landing site / token page

```bash
cd dashboard
npm install
npm run dev
```

Open <http://localhost:3000>.

## Environment variables

Documented in `bot/.env.example`. Real values are never committed.

| Variable | Used by | Purpose |
| --- | --- | --- |
| `TELEGRAM_BOT_TOKEN` | bot | Bot authentication |
| `GEMINI_API_KEY` | bot | AI transaction parsing |
| `SUPABASE_URL` | bot, dashboard | Supabase project URL |
| `SUPABASE_SERVICE_KEY` | bot, dashboard | Server-side DB access (never expose) |
| `DASHBOARD_BASE_URL` | bot | Base URL for the optional token link |

## Deployment

- **Bot (Render):** `render.yaml` builds the `Dockerfile` (Playwright image with
  Devanagari fonts). Set `TELEGRAM_BOT_TOKEN`, `GEMINI_API_KEY`, `SUPABASE_URL`,
  `SUPABASE_SERVICE_KEY` and `WEBHOOK_URL`, then point the Telegram webhook at
  `https://<service>/telegram`.
- **Landing site (Vercel):** project root `dashboard`, with `SUPABASE_URL` and
  `SUPABASE_SERVICE_KEY` as environment variables.

## Documentation

| Document | Contents |
| --- | --- |
| [`docs/00_Team_and_Contributions.md`](docs/00_Team_and_Contributions.md) | Team, roles and module ownership |
| [`docs/01_PRD_Product_Requirements_Document.md`](docs/01_PRD_Product_Requirements_Document.md) | Problem, users, scope |
| [`docs/02_SRS_Software_Requirements_Specification.md`](docs/02_SRS_Software_Requirements_Specification.md) | Functional and non-functional requirements |
| [`docs/03_System_Architecture.md`](docs/03_System_Architecture.md) | Architecture, DFD and data flow |
| [`docs/04_Use_Cases_and_Flows.md`](docs/04_Use_Cases_and_Flows.md) | Use cases and conversation flows |
| [`docs/05_Database_Schema_and_Storage.md`](docs/05_Database_Schema_and_Storage.md) | Tables, columns and constraints |
| [`docs/06_API_and_Integrations.md`](docs/06_API_and_Integrations.md) | Telegram, Gemini and Supabase integration |
| [`docs/07_Test_Plan_and_QA.md`](docs/07_Test_Plan_and_QA.md) | Test cases and results |
| [`docs/08_Project_Report_and_Conclusion.md`](docs/08_Project_Report_and_Conclusion.md) | Report summary and future scope |
| [`docs/09_AI_Usage_and_Credits.md`](docs/09_AI_Usage_and_Credits.md) | Where AI assistance was used |

Bot screenshots are in [`docs/screenshots/`](docs/screenshots/).

## Scope and limitations

- Input is text only — no voice notes, no receipt photos, no PDF uploads.
- The statement is shared as an image; a PDF export is a future enhancement.
- A token-based web view (`/d/<token>`) exists in `dashboard/` for development
  and demonstration; the bot's statement card is the primary report.

---

*MoneyMate — log money just by chatting.*
