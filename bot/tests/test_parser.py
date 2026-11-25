from parser import parse_expense_text


def test_expense_basic():
    res = parse_expense_text("20 ki water bottle")[0]
    assert res.intent == "expense"
    assert res.amount == 20
    assert res.category == "Food"


def test_expense_english():
    res = parse_expense_text("spent 500 on dinner")[0]
    assert res.intent == "expense"
    assert res.amount == 500
    assert res.category == "Food"


def test_lent():
    res = parse_expense_text("aaj 1000 Rahul ko diye")[0]
    assert res.intent == "lent"
    assert res.amount == 1000
    assert res.person.lower() == "rahul"


def test_settle_received():
    res = parse_expense_text("Rahul ne 800 wapis diye")[0]
    assert res.intent == "settle_received"
    assert res.amount == 800
    assert res.person.lower() == "rahul"


def test_settle_paid():
    res = parse_expense_text("maine Rahul ko 300 wapis diye")[0]
    assert res.intent == "settle_paid"
    assert res.amount == 300
    assert res.person.lower() == "rahul"


def test_borrowed():
    res = parse_expense_text("Rahul se 200 liye")[0]
    assert res.intent == "borrowed"
    assert res.amount == 200
    assert res.person.lower() == "rahul"


def test_income():
    res = parse_expense_text("salary aayi 50000")[0]
    assert res.intent == "income"
    assert res.amount == 50000


def test_travel():
    res = parse_expense_text("uber 300")[0]
    assert res.intent == "expense"
    assert res.amount == 300
    assert res.category == "Travel"


def test_shopping():
    res = parse_expense_text("shopping ki pantaloons se 2500")[0]
    assert res.intent == "expense"
    assert res.amount == 2500
    assert res.category == "Shopping"


def test_bills():
    res = parse_expense_text("bijli bill 1200")[0]
    assert res.intent == "expense"
    assert res.amount == 1200
    assert res.category == "Bills"


def test_health():
    res = parse_expense_text("medical fees 500")[0]
    assert res.intent == "expense"
    assert res.amount == 500
    assert res.category == "Health"


def test_entertainment():
    res = parse_expense_text("movie 300")[0]
    assert res.intent == "expense"
    assert res.amount == 300
    assert res.category == "Entertainment"


def test_needs_clarification():
    res = parse_expense_text("dinner ka bill diya")[0]
    assert res.intent == "expense"
    assert res.needs_clarification is True
    assert res.question is not None


def test_needs_clarification_person():
    res = parse_expense_text("diye 500")[0]
    assert res.intent == "lent"
    assert res.needs_clarification is True
    assert res.question is not None


def test_complex():
    res = parse_expense_text("got 500 from mom")[0]
    assert res.intent in ["income", "borrowed"]
    assert res.amount == 500


def test_multiple_transactions():
    res = parse_expense_text("kal uber 300 or aaj khana 200")
    assert len(res) == 2
    assert {tx.intent for tx in res} == {"expense"}
    assert [tx.amount for tx in res] == [300, 200]
