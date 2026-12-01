# API and Integrations

## 1. Telegram Bot API
The primary interface for user interaction.
- **Endpoint:** `api.telegram.org/bot<TOKEN>/setWebhook`
- **Webhook Implementation:** The backend exposes a `/telegram` POST route (plus `GET /health` for status).
- **Message Types Handled:** `message.text` only. The handler registers `filters.TEXT & ~filters.COMMAND`, so voice notes, photos and documents are ignored.

## 2. LLM Integration (Intent Extraction)
The backend uses a Large Language Model (e.g., Gemini 1.5 Flash or OpenAI GPT-4o-mini) to extract structured data from unstructured text.

**System Prompt Example:**
```text
You are a financial parsing assistant. The user will provide a sentence in English, Hindi, or Hinglish.
Extract the intent (expense, income, lent, borrowed), amount (as a number), category, and person's name (if applicable).
Respond ONLY with a valid JSON object.
```

## 3. Statement Rendering Service
There is no speech-to-text integration, because input is text only. The statement
is rendered server-side instead:
1. `statement_service.build_statement_html()` fills the HTML template with the
   range's transactions and the category breakdown.
2. Playwright launches headless Chromium and screenshots that HTML at a fixed
   viewport with `deviceScaleFactor` so the PNG stays sharp on phones.
3. The PNG is sent with `reply_photo` (statement card) or `reply_document`
   ("Original Document (High Quality)"). No PDF is produced.

## 4. Frontend Integrations
The Vercel-hosted landing page does not directly interact with the backend API to ensure complete decoupling. The frontend relies exclusively on native DOM APIs and handles its own local interactive simulation using Regex.
