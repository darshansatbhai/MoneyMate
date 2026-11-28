"""
Hinglish text se transaction nikalne wala part (Gemini 2.5 Flash).

Bot ka baaki code simple CRUD hai, asli "AI" sirf yahi file hai. Isliye prompt
aur schema dono ek hi jagah rakhe hain - kal ko accuracy improve karni ho to
sirf ye file kholni padegi.

Flow: text + current time -> Gemini -> JSON -> Pydantic model -> list

Schema Gemini ko hi de dete hain (response_schema), isliye output ka shape
guaranteed hai. Phir bhi json.loads ke baad Pydantic se validate karte hain,
taaki koi field missing ho to error yahin mile, DB me ganda data na jaaye.
"""

import json
import os
from typing import Optional

from dotenv import load_dotenv
from google import genai
from google.genai import types
from pydantic import BaseModel, Field

load_dotenv()

# Key na ho to client None rehta hai aur parse_expense_text clean error deta hai.
# Isse local setup me poora bot crash nahi hota.
_api_key = os.getenv("GEMINI_API_KEY")
client = genai.Client(api_key=_api_key) if _api_key else None

MODEL_NAME = "gemini-2.5-flash"


class ParsedTransaction(BaseModel):
    """
    Ek transaction ka shape. Field descriptions sirf documentation ke liye nahi
    hain - response_schema me ye hi Gemini ko batate hain ki kya extract karna
    hai, isliye wording change karte waqt dhyan rakhna.
    """

    intent: str = Field(
        description="One of: expense, income, lent, borrowed, settle_received, settle_paid"
    )
    amount: float = Field(description="The numeric amount of the transaction")
    category: str = Field(
        description="Category: Food, Travel, Bills, Shopping, Health, Entertainment, Other"
    )
    person: Optional[str] = Field(
        None, description="Person involved if it is an udhaar/settlement transaction"
    )
    note: Optional[str] = Field(None, description="Short description of the transaction")
    date: Optional[str] = Field(
        None,
        description=(
            "ISO 8601 timestamp (YYYY-MM-DDTHH:MM:SS) if the user mentions a specific "
            "date like yesterday, kal, or a specific day. Null if today/no date mentioned."
        ),
    )
    needs_clarification: bool = Field(
        False, description="True if vital info is missing (like amount)"
    )
    question: Optional[str] = Field(
        None, description="Question to ask if clarification is needed"
    )


class ParsedTransactionList(BaseModel):
    # Gemini ek message se multiple entries nikaal sakta hai
    # ("kal uber 300 or aaj khana 200"), isliye hamesha list return karate hain.
    transactions: list[ParsedTransaction] = Field(
        description="List of extracted transactions"
    )


# Prompt me examples isliye hain kyunki Hinglish me "diye" / "liye" ka matlab
# context pe depend karta hai. Udhaar vs expense ka farak sirf examples se
# clear hota hai - rules likhne se model confuse hota tha.
PARSER_PROMPT = """
You are a highly intelligent financial parsing assistant. Extract ALL transaction details from the user's message.
Respond strictly in JSON matching the schema, returning a list of transactions. Use the provided "Current Time Context" to resolve relative dates like "kal", "parso", "yesterday", or specific dates to absolute ISO 8601 timestamps.

Categories: Food, Travel, Bills, Shopping, Health, Entertainment, Other

Intent mapping:
- "Rahul ko 1000 diye" -> lent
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
"""


def parse_expense_text(text: str, current_time_str: str = "") -> list[ParsedTransaction]:
    """
    Ek message ko transactions ki list me badalta hai.

    current_time_str bot se aata hai kyunki "kal" ka matlab server ki date se
    nikalta hai. Time yahan andar calculate nahi karte, warna test me clock
    fix karna mushkil ho jaata.

    Sync function hai (Gemini SDK blocking hai), isliye bot.py ise
    asyncio.to_thread me chalata hai - nahi to poora event loop block ho jaata.
    """
    if not client:
        raise RuntimeError(
            "GEMINI_API_KEY missing hai - .env me daalo, warna parsing nahi hogi."
        )

    prompt = (
        f"Current Time Context (Resolve dates relative to this): {current_time_str}\n\n"
        f"User Message: {text}"
    )

    response = client.models.generate_content(
        model=MODEL_NAME,
        contents=prompt,
        config=types.GenerateContentConfig(
            system_instruction=PARSER_PROMPT,
            response_mime_type="application/json",
            response_schema=ParsedTransactionList,
            # temperature 0 rakha hai: same message pe same result chahiye,
            # creative output yahan kaam ka nahi hai.
            temperature=0.0,
        ),
    )

    payload = json.loads(response.text)
    return [ParsedTransaction(**item) for item in payload.get("transactions", [])]
