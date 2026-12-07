"""
bot/parser.py — Text ko transaction me badalne wala AI layer.

User ka message Gemini (2.5 Flash) ko jata hai aur wapas schema-validated
ParsedTransaction aata hai: kitna (amount), kis type ka (expense/income/udhaar/
settle), kaunsi category, kaunsa din aur note.
Gemini fail ho jaye ya key na ho to hinglish_engine.py ka rule-based parser
turant sambhal leta hai — bot kabhi band nahi hota.
"""

import json
import logging
import os
from typing import Optional

from dotenv import load_dotenv
from google import genai
from google.genai import types
from pydantic import BaseModel, Field

from hinglish_engine import collapse_amount_sums, explicit_date_numbers, parse_hinglish_message

load_dotenv()

logger = logging.getLogger(__name__)

# Initialize Gemini Client
api_key = os.getenv("GEMINI_API_KEY")
client = genai.Client(api_key=api_key) if api_key else None

class ParsedTransaction(BaseModel):
    intent: str = Field(description="One of: expense, income, lent, borrowed, settle_received, settle_paid")
    amount: float = Field(description="The numeric amount of the transaction")
    category: str = Field(description="Category: Food, Travel, Bills, Shopping, Health, Entertainment, Other")
    person: Optional[str] = Field(None, description="Person involved if it is an udhaar/settlement transaction")
    note: Optional[str] = Field(None, description="Short description of the transaction")
    date: Optional[str] = Field(None, description="ISO 8601 timestamp (YYYY-MM-DDTHH:MM:SS) if the user mentions a specific date like yesterday, kal, or a specific day. Null if today/no date mentioned.")
    needs_clarification: bool = Field(False, description="True if vital info is missing (like amount)")
    question: Optional[str] = Field(None, description="Question to ask if clarification is needed")

class ParsedTransactionList(BaseModel):
    transactions: list[ParsedTransaction] = Field(description="List of extracted transactions")

SYSTEM_INSTRUCTION = """
You are a highly intelligent financial parsing assistant. Extract ALL transaction details from the user's message.
Respond strictly in JSON matching the schema, returning a list of transactions. Use the provided "Current Time Context" to resolve relative dates like "kal", "parso", "yesterday", or specific dates to absolute ISO 8601 timestamps.

Categories: Food, Travel, Bills, Shopping, Health, Entertainment, Other

SUM vs SEPARATOR RULE: "300 + 350 rs" is ONE amount (650), not two transactions. A plus sign between two numbers with a currency word right after it is addition. Split only when different things are bought (e.g. "100 chai + 200 petrol").\nMONEY BACK RULE: "wapis mile", "wapas mila", "lauta diye", "returned", "refund", "cashback" means money came IN. Use intent "income" (or "settle_received" for an udhaar repayment), never expense.\nDATE vs AMOUNT RULE (very important): A day number that comes with a month name or an ordinal ("30 november", "29 nov ko", "1st ko") is a DATE, never the amount. Never turn "30 november" into ₹30. The real amount is the other, usually larger number in the same sentence. Put the correct date in "date" and keep the amount field for the bill value only.

- "Rahul ko 1000 diye" -> lent
- "Mujhe Rahul ko 1000 dena hai jo baki hai" / "Rahul ko 1000 dena hai" -> borrowed (User owes Rahul)
- "Rahul se 1000 lena hai jo baki hai" / "Rahul se 1000 lena hai" -> lent (Rahul owes user)
- "Rahul ne 800 wapis diye" -> settle_received
- "maine Rahul ko 300 wapis diye" -> settle_paid
- "Rahul se 200 liye" -> borrowed
- Buying something, paying for service -> expense
- Salary, getting money (not a loan) -> income

Examples:
1. "20 ki water bottle"
   {"transactions": [{"intent": "expense", "amount": 20, "category": "Food", "note": "water bottle", "needs_clarification": false, "date": null}]}
2. "kal uber 300 or aaj khana 200" (Context: 2024-10-08)
   {"transactions": [
     {"intent": "expense", "amount": 300, "category": "Travel", "note": "uber", "needs_clarification": false, "date": "2024-10-07T12:00:00"},
     {"intent": "expense", "amount": 200, "category": "Food", "note": "khana", "needs_clarification": false, "date": "2024-10-08T12:00:00"}
   ]}
3. "mere pass total philhal 1120 rs hai . okay usme se 620 online hai and baki 500 cash hai"
   {"transactions": [{"intent": "income", "amount": 1120, "category": "Other", "note": "initial balance", "needs_clarification": false, "date": null}]}
4. "diye 500"
   {"transactions": [{"intent": "lent", "amount": 500, "category": "Other", "needs_clarification": true, "question": "Kisko diye?", "date": null}]}
5. "1st ko 100 ka petrol, 2nd ko 200 ki coffee" (Context: Oct 2024)
   {"transactions": [
     {"intent": "expense", "amount": 100, "category": "Travel", "note": "petrol", "needs_clarification": false, "date": "2024-10-01T12:00:00"},
     {"intent": "expense", "amount": 200, "category": "Food", "note": "coffee", "needs_clarification": false, "date": "2024-10-02T12:00:00"}
   ]}
6. "dinner ka bill diya"
   {"transactions": [{"intent": "expense", "amount": 0, "category": "Food", "note": "dinner", "needs_clarification": true, "question": "Kitne ka bill tha?", "date": null}]}
7. "30 november ko 2565 bill hua Papa louise me, and 29 november ko 1130 bill hua BaghOne Restaurant me" (Context: 2024-12-01)
   {"transactions": [
     {"intent": "expense", "amount": 2565, "category": "Bills", "note": "Papa louise bill", "needs_clarification": false, "date": "2024-11-30T12:00:00"},
     {"intent": "expense", "amount": 1130, "category": "Food", "note": "BaghOne Restaurant bill", "needs_clarification": false, "date": "2024-11-29T12:00:00"}
   ]}
8. "Mummy se recharge ke 300 + 350 rs wapis mile"
   {"transactions": [{"intent": "income", "amount": 650, "category": "Other", "note": "Mummy se recharge wapas", "person": "Mummy", "needs_clarification": false, "date": null}]}
"""

CATEGORY_KEYWORDS = {
    "Travel": ["petrol", "diesel", "fuel", "cng", "uber", "ola", "auto", "cab", "metro", "bus", "train", "flight", "ticket", "vehicle", "fare", "toll", "rapido", "ride"],
    "Food": ["chai", "tea", "coffee", "water", "bottle", "khana", "dinner", "lunch", "breakfast", "nasta", "nashta", "swiggy", "zomato", "food", "cafe", "restaurant", "burger", "pizza", "samosa", "maggi", "snack", "snacks", "roti", "doodh", "milk", "biryani", "dhaba", "canteen"],
    "Bills": ["bijli", "electricity", "light bill", "bill", "recharge", "wifi", "rent", "gas", "cylinder", "broadband", "emi", "maintenance", "water bill"],
    "Shopping": ["shoes", "shoe", "clothes", "cloth", "kapde", "shirt", "pant", "jeans", "shopping", "amazon", "flipkart", "myntra", "dress", "tshirt", "watch", "pantaloons", "zara", "h&m"],
    "Health": ["medicine", "meds", "medical", "doctor", "hospital", "gym", "pharmacy", "tablet", "clinic", "fees", "treatment", "medicine", "dawa"],
    "Entertainment": ["movie", "cinema", "theatre", "netflix", "game", "gaming", "prime", "hotstar", "ticket", "party", "outing", "popcorn"],
}

def guess_category(text: str) -> str:
    text_low = text.lower()
    for cat, kws in CATEGORY_KEYWORDS.items():
        if any(kw in text_low for kw in kws):
            return cat
    return "Other"



def fallback_regex_parser(text: str, current_time_str: str = "") -> list[ParsedTransaction]:
    """Deterministic, resilient parser powered by the dedicated HinglishEngine."""
    raw_list = parse_hinglish_message(text, current_time_str)
    return [ParsedTransaction(**item) for item in raw_list]


def _guard_date_amounts(text: str, txs: list[ParsedTransaction], current_time_str: str) -> list[ParsedTransaction]:
    """Gemini kabhi date ke number ko amount bana deta hai. Sirf usi entry ko theek karo,
    baaki Gemini entries ko waise hi rakho (pehle poori list replace ho jati thi)."""
    date_numbers = explicit_date_numbers(text)
    if not date_numbers:
        return txs

    def is_date_amount(tx: ParsedTransaction) -> bool:
        try:
            return float(tx.amount).is_integer() and int(tx.amount) in date_numbers
        except (TypeError, ValueError):
            return False

    bad_indexes = {i for i, tx in enumerate(txs) if is_date_amount(tx)}
    if not bad_indexes:
        return txs

    logger.warning(
        "Gemini ne date ka number amount banaya (entries %s) - sirf wahi entries theek ho rahi hain.",
        sorted(bad_indexes),
    )
    fallback_txs = fallback_regex_parser(text, current_time_str)

    repaired: list[ParsedTransaction] = []
    for i, tx in enumerate(txs):
        if i not in bad_indexes:
            repaired.append(tx)
            continue
        if i < len(fallback_txs):
            # Fallback pehle date strip karta hai, isliye uska amount trust karo
            # (ho sakta hai asli amount bhi date number jitna hi ho).
            repaired.append(fallback_txs[i])
            continue
        # Sahi amount nahi mila: galat (date wala) amount save karne se behtar hai skip.
        logger.warning("Entry #%s ka sahi amount nahi mila, skip kar diya.", i)
    return repaired


def parse_expense_text(text: str, current_time_str: str = "") -> list[ParsedTransaction]:
    """Parse natural expense text via Gemini AI, with instant fallback to smart Hinglish engine."""
    # "300 + 350 rs" ek hi amount hai - Gemini aur fallback dono ko normalized text do.
    text = collapse_amount_sums(text)

    # 1. Try Gemini if client is initialized
    if client:
        try:
            prompt = f"Current Time Context (Resolve dates relative to this): {current_time_str}\n\nUser Message: {text}"
            response = client.models.generate_content(
                model='gemini-2.5-flash',
                contents=prompt,
                config=types.GenerateContentConfig(
                    system_instruction=SYSTEM_INSTRUCTION,
                    response_mime_type="application/json",
                    response_schema=ParsedTransactionList,
                    temperature=0.0
                ),
            )
            parsed_json = json.loads(response.text)
            txs = [ParsedTransaction(**t) for t in parsed_json.get("transactions", [])]
            if txs:
                return _guard_date_amounts(text, txs, current_time_str)
        except Exception as e:
            logger.warning(f"Gemini API request failed ({e}). Seamlessly engaging smart Hinglish fallback engine...")

    # 2. Smart Hinglish Fallback Engine (100% resilient offline / quota exceeded)
    fallback_txs = fallback_regex_parser(text, current_time_str)
    if fallback_txs:
        return fallback_txs

    return []

CHAT_SYSTEM_INSTRUCTION = """Tum MoneyMate ho - Telegram par ek friendly Indian paise/kharcha tracker.
Rules:
- Hinglish (Roman script) me 1-2 chhoti sentences me jawab do, jaise ek dost.
- Tum khud paisa save nahi kar sakte: entry tabhi banti hai jab user amount ke saath likhe.
  Jhooth mat bolo ki "save kar diya" ya "note kar liya".
- Agar user kharcha likhna chahta hai par amount nahi diya, ek line me amount pooch lo.
- Agar user total/summary maange to bolo: /report bhejo, ya range ke saath /statement.
- Koi naya amount, date ya transaction mat banao.
- Markdown, headings ya bullet list mat use karo. Zyada se zyada 2 emoji.
- Jawab 2-3 chhoti lines se lamba na ho (max 3 lines, max ~250 characters).
- User gaali de ya pareshan ho to shaant raho aur madad offer karo.
"""


def _limit_reply_lines(text: str, max_lines: int = 3, max_chars: int = 300) -> str:
    """AI kabhi lamba lecture de de - 2-3 lines me kaat do."""
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    trimmed = "\n".join(lines[:max_lines])
    if len(trimmed) > max_chars:
        trimmed = trimmed[:max_chars].rstrip(" ,.;:-") + "..."
    return trimmed


def generate_chat_reply(text: str, current_time_str: str = "", user_name: str = "") -> Optional[str]:
    """Normal baat-cheet ka jawab - sirf tab jab message me koi transaction na mile.

    Wahi GEMINI_API_KEY use hoti hai jo parsing me hai (ek key kaafi hai). AI fail
    ho jaye ya quota khatam ho to None lautata hai, taaki bot ka apna simple
    template chale - bot kabhi chup na rahe.
    """
    if not client:
        return None

    prompt = (
        f"User ka naam: {user_name or 'user'}\n"
        f"Ab ka time: {current_time_str}\n\n"
        f"User ka message: {text}\n\n"
        "Upar ke rules ke hisaab se ek short Hinglish reply likho."
    )
    try:
        response = client.models.generate_content(
            model="gemini-2.5-flash",
            contents=prompt,
            config=types.GenerateContentConfig(
                system_instruction=CHAT_SYSTEM_INSTRUCTION,
                temperature=0.7,
                max_output_tokens=160,
            ),
        )
        return _limit_reply_lines(response.text or "") or None
    except Exception as e:
        logger.warning("Chat reply fail hui (%s) - simple template use hoga.", e)
        return None
