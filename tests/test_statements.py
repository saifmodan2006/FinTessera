import pytest

from tests.test_accounting import OTHER, PREP, READ, SAMPLE, client, url
from tests.test_subledger import payment, settle


PATH = "/invoices/reconcile-statement"


@pytest.mark.parametrize("direction", ["purchase", "sale"])
def test_counterparty_statement_tracks_partial_payments_and_reversals(client, direction):
    party = "Glade Workshop"
    invoice = client.post("/documents/invoice", headers=PREP, json={
        **SAMPLE, "direction": direction, "party": party, "number": "ST-23", "total": "100.00",
    }).json()
    posted = settle(client, invoice)
    paid = settle(client, payment(client, invoice["id"], "ST-PAY", 2500).json())
    before = client.get("/reports", headers=READ).json()
    statement = {"party": party.lower(), "direction": direction, "as_of": "2026-07-12", "currency": "INR",
                 "lines": [{"invoice": "st-23", "outstanding_minor": 7500},
                           {"invoice": "EXTERNAL", "outstanding_minor": 2500}]}
    assert client.post(PATH, json=statement).status_code == 401
    reconciled = client.post(PATH, headers=READ, json=statement)
    assert reconciled.status_code == 200, reconciled.text
    report = reconciled.json()
    assert (report["statement_minor"], report["books_minor"], report["difference_minor"]) == (10000, 7500, 2500)
    assert [line["status"] for line in report["lines"]] == ["statement_only", "matched"]
    assert report["lines"][1]["journal_id"] == posted["id"]
    reordered = {**statement, "lines": list(reversed(statement["lines"]))}
    assert client.post(PATH, headers=READ, json=reordered).json()["statement_sha256"] == report["statement_sha256"]
    assert client.post(PATH, headers=OTHER, json=statement).json()["books_minor"] == 0

    historic = client.post(PATH, headers=READ, json={**statement, "as_of": "2026-07-11"}).json()
    assert historic["lines"][1]["difference_minor"] == -2500
    omitted = client.post(PATH, headers=READ, json={**statement, "lines": []}).json()
    assert [line["status"] for line in omitted["lines"]] == ["books_only"]
    assert client.get("/reports", headers=READ).json() == before
    reverse = client.post(f"/journals/{paid['id']}/reverse", headers=PREP, json={"booked": "2026-07-13"}).json()
    settle(client, reverse)
    later = client.post(PATH, headers=READ, json={**statement, "as_of": "2026-07-13"}).json()
    assert later["lines"][1]["books_minor"] == 10000
    assert later["lines"][1]["status"] == "amount_difference"


def test_duplicate_statement_references_and_other_currency_are_rejected(client):
    statement = {"party": "Glade Workshop", "direction": "purchase", "as_of": "2026-07-12", "currency": "INR",
                 "lines": [{"invoice": "IN-01", "outstanding_minor": 100},
                           {"invoice": "in-01", "outstanding_minor": 100}]}
    assert client.post(PATH, headers=READ, json=statement).status_code == 422
    assert client.post(PATH, headers=READ, json={**statement, "currency": "USD", "lines": []}).status_code == 422
