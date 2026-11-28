# AI Usage & Credits

Ye document batata hai ki project me AI ka use **kahan** hua — product ke andar
(feature ke roop me) aur bahar (banane ke process me). College submission me ye
transparency chahiye, aur chhupane se risk hi zyada hai.

---

## 1. Product ke andar AI

MoneyMate ka core feature hi ek language model par chalta hai.

| Kya | Detail |
| --- | --- |
| Provider | Google Gemini API (`google-genai` Python SDK) |
| Model | `gemini-2.5-flash` |
| File | `bot/parser.py` |
| Input | User ka normal chat message (Hindi / English / Hinglish) |
| Output | Strict JSON — intent, amount, category, person, note, date |
| Config | `temperature = 0.0`, `response_mime_type = "application/json"`, `response_schema = ParsedTransactionList` |

`temperature = 0.0` isliye rakha ki same message par same output aaye — paisa
wala data guesswork par nahi chalna chahiye.

**Validation:** model ka JSON seedha database me nahi jata. Pydantic
(`ParsedTransaction`) se validate hota hai; amount missing ho ya person missing
ho to `needs_clarification = true` set hota hai aur bot user se sawal poochta hai.

**Intents (6):** `expense`, `income`, `lent`, `borrowed`, `settle_paid`,
`settle_received`.

**Categories:** Food, Travel, Bills, Shopping, Health, Entertainment, Other.

---

## 2. Build ke dauran AI

| Kahan | Tool | Kis kaam me |
| --- | --- | --- |
| Dashboard aur landing ka code | Codebuff (AI coding agent) | Next.js components, styling fixes, route debugging |
| Documentation ka pehla draft | ChatGPT / Gemini | SRS aur report ka structure, jo baad me team ne rewrite kiya |
| Parser ke test cases ka draft | Gemini | Hinglish sentences suggest karne ke liye |

**Kya AI ne nahi kiya:** design decisions, database schema ka final shape,
udhaar/settlement ka business logic, Gemini prompt ke rules, actual testing aur
report ki final wording — ye team ne khud decide aur verify kiya.

---

## 3. Kahan AI use nahi hua (jaan-boojh kar)

- **Category mapping** — bot ke andar fixed list hai, model jo bole wo hi nahi chalta.
- **Udhaar ka hisaab** — `lent`, `borrowed` aur settlements ka balance SQL rows se
  banta hai, koi model guess nahi karta.
- **Dashboard ka access** — token database me check hota hai, AI se koi wasta nahi.
- **Privacy/Terms pages** — team ne khud likhe, generic template copy nahi kiya.

---

## 4. Limits jo hum maante hain

- Gemini free tier par per-minute quota hai; heavy use par reply late aa sakta hai.
- Bahut ambiguous message ("diye 500") par bot sawal poochta hai — ye feature hai,
  bug nahi, lekin extra message ka effort user ko karna padta hai.
- Group chat me splitting support nahi hai; abhi har user ka apna private ledger hai.
- Model ka output 100% deterministic nahi hota, isliye validate karke hi save karte hain.

---

## 5. Credentials

- Gemini API key, Supabase service key aur Telegram bot token `.env` me hain, jo
  `.gitignore` me hai — repo me kabhi commit nahi hue.
- Purana Telegram token rotate kar diya gaya hai.
- Screenshots aur report me keys masked hain.

**Statement:** No paid API keys or credentials are included in this repository.
