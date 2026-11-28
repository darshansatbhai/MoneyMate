"""
Supabase ke saath saara database ka kaam yahin se hota hai.

Bot ke handlers directly supabase ko touch nahi karte, sirf ye do functions
bulate hain - isse kal ko table/column badalna ho to sirf yahi file chhedni
padti hai.

Note: yahan service key use hoti hai (bot server side chalta hai), isliye
RLS bypass hota hai. Isi liye ye file dashboard me kabhi import nahi honi
chahiye - wahan alag server client hai.
"""

import os
import uuid
import logging

from dotenv import load_dotenv
from supabase import create_client, Client

load_dotenv()
logger = logging.getLogger(__name__)

SUPABASE_URL = os.getenv("SUPABASE_URL")
SUPABASE_SERVICE_KEY = os.getenv("SUPABASE_SERVICE_KEY")

# Placeholder values .env.example se copy ho jaate hain, unse client banane
# ka koi matlab nahi - isliye unhe bhi invalid maan rahe hain.
if (
    SUPABASE_URL
    and SUPABASE_SERVICE_KEY
    and SUPABASE_URL != "your_supabase_project_url"
):
    try:
        supabase: Client | None = create_client(SUPABASE_URL, SUPABASE_SERVICE_KEY)
    except Exception as exc:
        logger.error("Supabase client ban nahi paya: %s", exc)
        supabase = None
else:
    supabase = None
    logger.warning(
        "SUPABASE_URL / SUPABASE_SERVICE_KEY missing - bot chalega par "
        "kuch save nahi hoga."
    )


def upsert_user(telegram_id: int, name: str) -> dict | None:
    """
    User ko laao, na mile to bana do. Return me poora row (id + dashboard_token)
    milta hai kyunki aage save_transaction aur dashboard link dono ko id chahiye.

    Purane users me dashboard_token khaali ho sakta hai (token baad me add hua
    tha), aise case me token generate karke update kar dete hain - warna unka
    /report link tuta hua aata.
    """
    if not supabase:
        return None

    try:
        existing = (
            supabase.table("users")
            .select("*")
            .eq("telegram_id", telegram_id)
            .execute()
        )

        if existing.data:
            user = existing.data[0]

            if not user.get("dashboard_token"):
                token = str(uuid.uuid4())
                updated = (
                    supabase.table("users")
                    .update({"dashboard_token": token})
                    .eq("id", user["id"])
                    .execute()
                )
                # Update fail ho gaya to purana row hi wapas kar dete hain,
                # token ke bina bhi baaki bot chalta rahega.
                if updated.data:
                    return updated.data[0]

            return user

        created = (
            supabase.table("users")
            .insert(
                {
                    "telegram_id": telegram_id,
                    "name": name,
                    "dashboard_token": str(uuid.uuid4()),
                }
            )
            .execute()
        )

        if created.data:
            return created.data[0]

    except Exception as exc:
        logger.error("upsert_user fail hua (telegram_id=%s): %s", telegram_id, exc)

    return None


def save_transaction(user_id: str, tx_data: dict) -> dict | None:
    """
    Parser ka ek transaction row me badal ke insert karta hai.

    Do cheezein jaan-boojh ke aisi hain:
    - person ko description ke andar "[Rahul] movie" ki tarah rakha hai.
      Alag column nahi banaya kyunki schema me person field nahi tha aur
      dashboard isi format ko tod ke udhaar ka hisaab nikalta hai.
    - Agar user ne "kal ka khana" bola ho to parser date deta hai, aur wahi
      created_at ban jaata hai - warna DB ka default now() lagta hai.
    """
    if not supabase:
        return None

    try:
        note = tx_data.get("note") or ""
        person = tx_data.get("person") or ""
        description = f"[{person}] {note}".strip() if person else note

        row = {
            "user_id": user_id,
            "amount": float(tx_data.get("amount", 0.0)),
            "currency": "INR",
            "category": tx_data.get("category", "Other"),
            "transaction_type": tx_data.get("transaction_type", "expense"),
            "description": description,
        }

        # Sirf tab override karo jab parser ne sach me date nikaali ho.
        if tx_data.get("date"):
            row["created_at"] = tx_data["date"]

        inserted = supabase.table("transactions").insert(row).execute()
        if inserted.data:
            return inserted.data[0]

    except Exception as exc:
        logger.error("save_transaction fail hua (user_id=%s): %s", user_id, exc)

    return None
