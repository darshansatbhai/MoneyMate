"""bot/trip.py — Group (travel) trip ledger ka hisaab aur settle-up.

Group me bheji gayi entries `transactions.chat_id` ke saath save hoti hain, isliye
trip ka total ek jagah milta hai. Yahan sirf hisaab aur text banata hai — DB ka
kaam db.py me hai.
"""

import html

DEFAULT_CURRENCY = "₹"


def settle_up(payers: dict[str, float]) -> list[tuple[str, str, float]]:
    """Equal split ke hisaab se 'kaun kisko kitna de' ki list.

    payers: {naam: kitna kharch kiya}
    Return: [(dene wala, lene wala, amount), ...] — amount positive, 2 decimal.
    """
    payers = {name: float(amount) for name, amount in payers.items() if float(amount) > 0}
    if len(payers) < 2:
        return []

    total = sum(payers.values())
    share = total / len(payers)

    debtors = []  # (name, kitna dena hai)
    creditors = []  # (name, kitna lena hai)
    for name, paid in payers.items():
        balance = round(paid - share, 2)
        if balance > 0.01:
            creditors.append([name, balance])
        elif balance < -0.01:
            debtors.append([name, -balance])

    transfers = []
    i = j = 0
    while i < len(debtors) and j < len(creditors):
        amount = round(min(debtors[i][1], creditors[j][1]), 2)
        if amount > 0.01:
            transfers.append((debtors[i][0], creditors[j][0], amount))
        debtors[i][1] = round(debtors[i][1] - amount, 2)
        creditors[j][1] = round(creditors[j][1] - amount, 2)
        if debtors[i][1] <= 0.01:
            i += 1
        if creditors[j][1] <= 0.01:
            j += 1

    return transfers


def format_trip_summary(summary: dict) -> str:
    """group_summary() ke dict ko Telegram HTML message me badlo."""
    count = int(summary.get("count") or 0)
    total = float(summary.get("total") or 0)
    payers = summary.get("payers") or {}

    if count == 0:
        return (
            "🧾 <b>Trip ledger khaali hai.</b>\n\n"
            "Is group me koi kharcha likho — jaise <code>200 cab</code> — "
            "main sab ek hi jagah jodta rahunga."
        )

    lines = [f"🧾 <b>Trip kharcha:</b> ₹{total:,.2f} · {count} entries"]

    if payers:
        lines.append("\n<b>Kisne kitna diya:</b>")
        for name, amount in sorted(payers.items(), key=lambda item: -item[1]):
            lines.append(f"• {html.escape(str(name))} — ₹{float(amount):,.2f}")

    transfers = settle_up({name: float(amount) for name, amount in payers.items()})
    if transfers:
        lines.append("\n<b>Settle-up (barabar split):</b>")
        for debtor, creditor, amount in transfers:
            lines.append(
                f"• {html.escape(str(debtor))} → {html.escape(str(creditor))}: ₹{amount:,.2f}"
            )
    elif len(payers) >= 2:
        lines.append("\n✅ Sab barabar hai — kisi ko kuch dena nahi.")

    return "\n".join(lines)


def format_personal_note() -> str:
    return (
        "ℹ️ <b>Group trip ledger</b>\n\n"
        "Is group me jo bhi kharcha likha jayega wo <b>ek hi trip ledger</b> me jayega "
        "(kisne diya, kitna — sab alag se).\n\n"
        "Total dekhne ke liye <b>/trip</b> bhejo."
    )
