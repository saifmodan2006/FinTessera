import pytest

from tests.test_accounting import APPROVER, OTHER, PREP, READ, approve, client, execute, url


def post(client, draft):
    assert draft.status_code == 201, draft.text
    run = draft.json()
    authorization = approve(client, run)
    assert authorization.status_code == 200, authorization.text
    result = execute(client, run, authorization.json()["token"])
    assert result.status_code == 200, result.text
    return run, result.json()["journal"]


@pytest.mark.parametrize("direction,gain,account", [("purchase", -600, "5100"), ("sale", 600, "4100")])
def test_approved_foreign_payment_uses_dated_cash_and_carrying_value(client, direction, gain, account):
    for day, value in (("08", "80"), ("09", "86"), ("10", "78")):
        assert client.post("/fx/rates", headers=APPROVER, json={
            "booked": "2026-07-" + day, "currency": "USD", "inr_per_unit": value, "source": "Synthetic FX fixture",
        }).status_code == 201
    invoice, _ = post(client, client.post("/fx/invoices", headers=PREP, json={
        "booked": "2026-07-08", "currency": "USD", "amount": "3.00",
        "number": "FX-073", "party": "Synthetic company", "direction": direction,
    }))
    data = {"booked": "2026-07-09", "invoice_id": invoice["id"], "currency": "USD", "amount": "1.00",
            "reference": "FX-PARTIAL"}
    denied = client.post("/fx/settlements", headers=OTHER, json=data)
    assert denied.status_code == 403
    first = client.post("/fx/settlements", headers=PREP, json=data)
    stale = client.post("/fx/settlements", headers=PREP, json={**data, "reference": "FX-STALE"})
    run, journal = post(client, first)
    assert run["evidence"]["amount"] == 8000
    assert run["evidence"]["settlement"]["base_minor"] == 8600
    assert run["evidence"]["realized_gain_loss_minor"] == gain
    assert account in {line["account"] for line in journal["lines"]}
    assert sum(line["debit"] - line["credit"] for line in journal["lines"]) == 0
    assert client.post("/payments", headers=PREP, json={
        "booked": data["booked"], "invoice_id": invoice["id"], "amount": 100, "reference": "BASE-PAY",
    }).status_code == 409
    competing = stale.json()
    token = approve(client, competing).json()["token"]
    assert execute(client, competing, token).status_code == 409
    graph = client.get(f"/journals/{journal['id']}/evidence-graph", headers=READ).json()
    assert next(node for node in graph["nodes"] if node["kind"] == "fx_settlement")["detail"]["realized_gain_loss_minor"] == gain

    final = {**data, "reference": "FX-REMAINDER", "booked": "2026-07-10", "amount": "2.00"}
    assert client.post("/fx/settlements", headers=PREP, json={**final, "amount": "2.01"}).status_code == 409
    _, settlement = post(client, client.post("/fx/settlements", headers=PREP, json=final))

    def balance():
        return next(row["remaining"] for row in client.get("/invoices", headers=READ).json()
                    if row["id"] == invoice["id"])

    assert balance() == 0
    post(client, client.post(f"/journals/{settlement['id']}/reverse", headers=PREP, json={"booked": "2026-07-11"}))
    assert balance() == 16000
