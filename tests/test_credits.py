from concurrent.futures import ThreadPoolExecutor

import pytest

from tests.test_accounting import OTHER, PREP, READ, SAMPLE, approve, client, execute, url
from tests.test_subledger import settle


def create(client, path, **payload):
    result = client.post(path, headers=PREP, json=payload)
    assert result.status_code == 201, result.text
    return result.json()


@pytest.mark.parametrize(("direction", "control", "open_account"), [("purchase", "1200", "2000"), ("sale", "2100", "1100")])
def test_advance_application_refund_and_dated_reversal(client, direction, control, open_account):
    invoice = create(client, "/documents/invoice", **{**SAMPLE, "direction": direction, "total": "100.00"})
    settle(client, invoice)
    advance = create(client, "/credits/advances", direction=direction, party=SAMPLE["party"],
                     reference="ADV-01", booked="2026-07-09", amount=6000)
    assert client.get("/credits", headers=READ).json() == []
    assert client.post(f"/runs/{advance['id']}/approve", headers=PREP, json={"digest": advance["digest"]}).status_code == 403
    posted = settle(client, advance)
    path = f"/credits/{advance['id']}"
    overlap = {"invoice_id": invoice["id"], "booked": "2026-07-10", "amount": 4000}
    applications = [create(client, path + "/apply", reference=reference, **overlap) for reference in ("USE-1", "USE-2")]
    tokens = [approve(client, run).json()["token"] for run in applications]
    with ThreadPoolExecutor(max_workers=2) as pool:
        outcomes = list(pool.map(lambda pair: execute(client, *pair), zip(applications, tokens)))
    assert sorted(result.status_code for result in outcomes) == [200, 409]
    applied = next(result.json()["journal"] for result in outcomes if result.status_code == 200)
    assert client.get("/invoices", headers=READ).json()[0]["remaining"] == 6000
    assert client.get("/credits?through=2026-07-09", headers=READ).json()[0]["remaining_minor"] == 6000
    assert client.get("/credits?through=2026-07-10", headers=READ).json()[0]["remaining_minor"] == 2000
    assert client.get("/credits", headers=OTHER).json() == []
    trace = client.get(f"/journals/{applied['id']}/evidence-graph", headers=READ).json()
    assert any(edge["to"] == posted["id"] and edge["relation"] == "consumes_credit" for edge in trace["edges"])
    report = client.get("/reports", headers=READ).json()
    assert report["debits"] == report["credits"]
    accounts = {row["code"]: row["balance"] for row in report["accounts"]}
    assert accounts[control] == 2000
    check = client.post("/agents/credit-register-review", headers=READ, content=b"").json()
    assert check["model_calls"] == 0
    assert not check["result"]["escalate"]
    assert {"direction": direction, "account": control, "available_minor": 2000, "ledger_minor": 2000} in check["result"]["controls"]
    # Use the change between dated snapshots because the demo seeds existing entries.
    before = client.get("/reports?through=2026-07-09", headers=READ).json()
    assert accounts[open_account] == next(row["balance"] for row in before["accounts"] if row["code"] == open_account) - 4000
    assert client.post(path + "/refund", headers=PREP, json={"reference": "EXCESS", "booked": "2026-07-11", "amount": 2001}).status_code == 409
    refund = settle(client, create(client, path + "/refund", reference="REFUND-1", booked="2026-07-11", amount=2000))
    assert client.get("/credits", headers=READ).json()[0]["remaining_minor"] == 0
    reversal = create(client, f"/journals/{refund['id']}/reverse", booked="2026-07-12")
    settle(client, reversal)
    assert client.get("/credits", headers=READ).json()[0]["remaining_minor"] == 2000


def test_credit_note_requires_original_invoice_and_preserves_historical_scope(client):
    invoice = create(client, "/documents/invoice", **{**SAMPLE, "total": "100.00"})
    settle(client, invoice)
    other = create(client, "/documents/invoice", **{**SAMPLE, "number": "OTHER", "total": "100.00"})
    settle(client, other)
    note = create(client, "/credits/notes", invoice_id=invoice["id"], reference="NOTE-01",
                  booked="2026-07-09", amount=3000)
    journal = settle(client, note)
    path = f"/credits/{note['id']}/apply"
    data = {"reference": "NOTE-USE", "booked": "2026-07-10", "amount": 2000}
    assert client.post(path, headers=PREP, json={**data, "invoice_id": other["id"]}).status_code == 409
    applied = settle(client, create(client, path, **data, invoice_id=invoice["id"]))
    assert client.post(path, headers=PREP, json={**data, "invoice_id": invoice["id"], "amount": 1000}).status_code == 409
    credit = client.get("/credits", headers=READ).json()[0]
    assert credit["original_invoice_id"] == invoice["id"]
    assert credit["remaining_minor"] == 1000
    reversal = create(client, f"/journals/{journal['id']}/reverse", booked="2026-07-12")
    token = approve(client, reversal).json()["token"]
    assert execute(client, reversal, token).status_code == 409
    settle(client, create(client, f"/journals/{applied['id']}/reverse", booked="2026-07-11"))
    assert execute(client, reversal, token).status_code == 200
    assert client.get("/credits?through=2026-07-10", headers=READ).json()[0]["remaining_minor"] == 1000
    assert client.get("/credits?through=2026-07-11", headers=READ).json()[0]["remaining_minor"] == 3000
    assert client.get("/credits?through=2026-07-12", headers=READ).json() == []


def test_closed_period_and_unscoped_credit_drafts_are_rejected(client):
    payload = {"direction": "purchase", "party": "Synthetic Supplier", "reference": "OLD", "booked": "2025-01-01", "amount": 100}
    assert client.post("/credits/advances", headers=PREP, json=payload).status_code == 409
    assert client.post("/credits/advances", headers=READ, json={**payload, "booked": "2026-07-09"}).status_code == 403
