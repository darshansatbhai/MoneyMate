# MoneyMate 💸

An AI-powered Telegram bot that tracks expenses just by chatting — plus a secure web dashboard that shows the user's ledger, charts and Udhaar (lending) balances.

**College project** · B.Tech 3rd Year · Submission: 21 December

**Repo:** https://github.com/darshansatbhai/MoneyMate · **Live site:** https://moneymate-website.vercel.app · **Bot:** https://t.me/HeyMoneyMate_bot

**Team:** Darshan Satbhai (2402106047) · Anant Bhavsar (2402106004) · Saumya Bansal (2402106001) · Riya Koshti (2402106013) — full split in [CONTRIBUTORS.md](CONTRIBUTORS.md) and [docs/00_Team_and_Contributions.md](docs/00_Team_and_Contributions.md).

---

## What it does

- **Chat-based entry** — send a message like `kal uber 300` or `Rahul ko 500 diye dinner ke liye` to the Telegram bot.
- **AI parsing** — Gemini 2.5 Flash turns free-form Hindi / Hinglish / English into structured transactions (intent, amount, category, person, note).
- **Multiple entries in one message** — `1st ko 100 ka petrol, 2nd ko 200 ki coffee` is split into two transactions.
- **Udhaar tracking** — `lent`, `borrowed`, `settle_paid`, `settle_received` with a per-person balance.
- **Private dashboard** — every user gets a random `dashboard_token`; the bot shares `https://<domain>/d/<token>`. No signup, no password, no public listing.
- **Reports** — income vs expense summary, category charts, transaction history and a PDF statement export.

## Architecture at a glance

```
Telegram App ──► FastAPI webhook (Python) ──► Gemini 2.5 Flash (parse)
                        │
                        ▼
                  Supabase PostgreSQL
                        │
  Browser ──► Next.js dashboard (/d/<token>) ──► /api/d/<token> (server, service key)
```

Secrets stay on the server. The browser never receives the Supabase service key; the dashboard reads data through a Next.js route handler.

## Folder structure

```
MoneyMate-Website/
├── bot/                        Python backend
│   ├── bot.py                  Bot entry point + command handlers
│   ├── parser.py               AI transaction parser (Gemini)
│   ├── db.py                   Supabase queries
│   ├── webhook.py              FastAPI webhook + /health
│   ├── scripts/                Manual DB helpers (schema check, dummy data, token lookup)
│   ├── tests/                  Parser tests
│   ├── requirements.txt
│   ├── Procfile                Render / Railway process definition
│   └── .env.example            Environment template (copy to .env)
│
├── dashboard/                  Next.js 16 app (landing site + dashboard)
│   ├── src/app/                Routes: `/` (landing), `/d/[token]`, `/api/d/[token]`
│   ├── src/components/         Dashboard UI (charts, tables, PDF export)
│   ├── src/lib/                Server-side Supabase client
│   ├── public/                 Static landing site, pages and assets
│   ├── next.config.ts          Rewrite `/` → `/landing.html`
│   ├── vercel.json             Security headers + caching
│   └── README.md
│
├── docs/                       College documentation (PRD, SRS, architecture, test plan…)
├── _unused/                    Nothing here is used by the app — safe to delete (see its README)
└── README.md
```

## Tech stack

| Layer | Technology |
| --- | --- |
| Bot backend | Python 3.12, FastAPI, python-telegram-bot 21, Uvicorn |
| AI parsing | Google Gemini 2.5 Flash (`google-genai`), Pydantic schema |
| Database | Supabase (PostgreSQL) |
| Web app | Next.js 16 (App Router), React 19, TypeScript, Tailwind CSS 4 |
| Charts / PDF | Recharts, Lucide icons, jsPDF + jspdf-autotable |
| Hosting | Vercel (dashboard), Render / Railway (bot) |

## Local setup

### 1. Bot backend

```bash
cd bot
python -m venv .venv
source .venv/Scripts/activate     # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env              # then fill in real values
uvicorn webhook:app --reload --port 8000
```

For local polling without a public webhook, run `python bot.py`.

### 2. Dashboard

```bash
cd dashboard
npm install
npm run dev
```

Open <http://localhost:3000>. `/` serves the landing page, and `/d/<token>` opens a dashboard when the token exists in the `users` table.

## Environment variables

Documented in `bot/.env.example`. Real values are never committed.

| Variable | Used by | Purpose |
| --- | --- | --- |
| `TELEGRAM_BOT_TOKEN` | bot | Bot authentication |
| `GEMINI_API_KEY` | bot | AI transaction parsing |
| `SUPABASE_URL` | bot, dashboard | Supabase project URL |
| `SUPABASE_SERVICE_KEY` | bot, dashboard | Server-side DB access (never expose) |
| `DASHBOARD_BASE_URL` | bot | Base URL used to build `/d/<token>` links |

## Deployment

- **Dashboard (Vercel):** set the project **Root Directory** to `dashboard`, then add `SUPABASE_URL` and `SUPABASE_SERVICE_KEY` as environment variables.
- **Bot (Render / Railway):** deploy the `bot/` folder using its `Procfile`, set the same variables plus `TELEGRAM_BOT_TOKEN`, `GEMINI_API_KEY` and `DASHBOARD_BASE_URL`, then point the Telegram webhook at `https://<service>/telegram`.

## Documentation

Project documents live in [`docs/`](docs/): PRD, SRS, system architecture, use cases, database schema, API/integrations, test plan and project report.

## Known issues

- Rate limit (20 messages/minute) memory me hai — server restart pe reset ho jaata hai.
- Bot sirf 1-on-1 chat ke liye hai, group chat support nahi hai.
- Udhaar person ke naam se match hota hai; `Rahul` aur `rahul kumar` alag maane jaate hain.
- Gemini ka free-tier quota khatam hone par nayi entry save nahi hoti (bot error deta hai).

## Credits (AI tools)

- **Product:** transaction parsing Google **Gemini 2.5 Flash** se hoti hai (`google-genai` + Pydantic schema).
- **Development:** code aur docs me **Codebuff** (AI coding agent) ki madad li gayi — refactoring, dashboard code aur document structure. Design decisions, testing aur final wording team ne kiya.
- AI tools ki poori list aur acknowledgment line: [docs/09_AI_Usage_and_Credits.md](docs/09_AI_Usage_and_Credits.md).
- Is repository me koi API key ya credential commit nahi hai.

---

*MoneyMate — Log expenses just by chatting.*
