# System Architecture

## 1. High-Level Architecture Diagram
The architecture is divided into three core tiers:
1. **Client Tier:** Telegram App (iOS, Android, Desktop) & Web Browser (Landing Page).
2. **Logic Tier:** Python (FastAPI) Webhook Server & AI Parser (LLM).
3. **Data Tier:** PostgreSQL Database & Cloud Storage.

## 2. Components
### 2.1 Web & Landing Page
- Hosted on Vercel.
- Built using vanilla HTML, CSS, and JS (Zero-dependency architecture).
- Focuses on SEO, fast load times, and explaining product features through interactive DOM simulations.

### 2.2 Telegram Bot Webhook
- A Python 3.11 service built with **FastAPI** (`bot/webhook.py`, served by `uvicorn`) whose `POST /telegram` route receives updates from the Telegram API.
- Runs python-telegram-bot v21.4 in webhook mode; every request must carry the `X-Telegram-Bot-Api-Secret-Token` header, so forged calls are rejected with `403`.
- Exposes a `GET /health` route for the host's uptime checks.
- Deployed as an always-on process (`bot/Procfile` -> `uvicorn webhook:app`), so it runs 24/7 without a laptop.
- Handles user authentication (via Telegram ID).
- Routes text messages to the AI Parser; only `message.text` is accepted and attachments are ignored.

### 2.3 AI NLP Parser
- Uses an LLM (e.g., Gemini or OpenAI) via system prompts.
- Takes unstructured text and returns a strictly formatted JSON object containing `intent`, `amount`, `category`, and `person`.
- No speech-to-text step exists, because the bot accepts text only.

### 2.4 Database (PostgreSQL)
- Relational database to ensure ACID compliance for financial records.
- Stores user profiles, ledger entries, and categorized expenses.

## 3. Data Flow
1. User sends message in Telegram.
2. Telegram API forwards message to Webhook.
3. Webhook sends text to LLM for parsing.
4. LLM returns JSON structured data.
5. Webhook writes data to PostgreSQL.
6. Webhook replies to user via Telegram API with a confirmation message.
