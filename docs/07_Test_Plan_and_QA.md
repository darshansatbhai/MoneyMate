# Test Plan and QA

## 1. Testing Strategy
MoneyMate has two parts that can fail silently: the AI parser (wrong intent or
amount) and the webhook to database path (an entry can be lost). Testing therefore
targets those two first; the landing page and dashboard are checked last.

## 2. Automated unit tests

`bot/tests/` holds 33 cases in three files (`test_parser.py`, `test_hinglish_engine.py`, `test_statement.py`) and runs with `pytest`. Last run: 33 passed.

- all six intents: `expense`, `income`, `lent`, `borrowed`, `settle_paid`,
  `settle_received`
- categories: Food, Travel, Bills, Shopping, Health, Entertainment
- two entries in one message: "1st ko 100 ka petrol, 2nd ko 200 ki coffee"
- relative dates: "kal", "parso"
- a clarification case where the amount is missing

Example cases:

- "chai 20" -> `expense`, 20, Food
- "kal rahul ko 500 diye" -> `lent`, 500, person = Rahul

Before a row is written, the model's JSON is validated by the Pydantic
`ParsedTransaction` schema. A missing amount or person sets
`needs_clarification = true`, so the bot asks a question instead of saving a bad
row.

## 3. Webhook and database checks (manual)

- `POST /telegram` with a mocked Telegram update -> HTTP 200 and one new row in
  `transactions`.
- Wrong `X-Telegram-Bot-Api-Secret-Token` header -> HTTP 403 and no row.
- `GET /health` returns `status`, the deployed `commit` and the `db` the process
  is actually talking to, which is how the wrong Supabase project was found.
- Supabase unreachable -> the bot says the entry could not be saved instead of
  quietly dropping it (fixed in commit `0c7a258`).
- Telegram retrying an update creates a second row: duplicate protection by
  `update_id` is not implemented yet and is listed as pending work.

## 4. User acceptance testing

The deployed bot is used with the team's own Telegram accounts and a few
classmates: the same message twice, a Hinglish message, an Udhaar message, then
`/report`, `/owed` and the inline "Undo" button. Notes on tone and accuracy are
collected after each round and go into the next parser prompt change.

## 5. What was deliberately not tested

- **Load testing.** No JMeter or concurrency run was done. The bot runs as a
  single Render instance and the Gemini free tier has a per-minute quota, so
  those numbers were never measured and are not claimed anywhere.
- **Voice notes.** The bot accepts text messages only (`filters.TEXT`); voice
  input is listed as future work in the report.
