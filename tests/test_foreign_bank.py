from tests.test_accounting import APPROVER, OTHER, PREP, READ, client, url
from tests.test_fx_settlement import post


def test_foreign_bank_mixed_group_exact_residuals_and_controlled_reversal(client):
    for day, value in (("08", "80"), ("09", "82"), ("10", "83")):
        assert client.post("/fx/rates", headers=APPROVER, json={
            "booked": "2026-07-" + day, "currency": "USD", "inr_per_unit": value, "source": "Synthetic rate table",
        }).status_code == 201
    invoice, _ = post(client, client.post("/fx/invoices", headers=PREP, json={
        "booked": "2026-07-08", "currency": "USD", "amount": "100.00",
        "number": "FX-BANK-SALE", "party": "Synthetic customer", "direction": "sale",
    }))
    run, settlement = post(client, client.post("/fx/settlements", headers=PREP, json={
        "booked": "2026-07-09", "invoice_id": invoice["id"], "currency": "USD", "amount": "40.00", "reference": "FX-PAY",
    }))
    assert run["evidence"]["foreign_remaining_minor"] == 6000
    assert run["evidence"]["realized_gain_loss_minor"] == 8000
    legs = []
    for action, amount in (("fee", "2.00"), ("supplier_refund", "1.00")):
        _, journal = post(client, client.post("/bank/foreign/journal-drafts", headers=PREP, json={
            "booked": "2026-07-09", "currency": "USD", "action": action, "amount": amount,
            "counterpart": "5000", "reference": "FX-" + action,
        }))
        legs.append(journal["id"])
    rows = [{"booked": "2026-07-09", "currency": "USD", "direction": "credit", "amount": "39.00", "reference": "net-payout"},
            {"booked": "2026-07-10", "currency": "USD", "direction": "credit", "amount": "39.00", "reference": "other-rate"}]
    path = "/bank/foreign"
    imported = client.post(path + "/import", headers=PREP, json={"rows": rows})
    assert imported.status_code == 201, imported.text
    assert imported.json()["inserted"] == 2
    assert client.post(path + "/import", headers=PREP, json={"rows": rows}).json()["duplicates"] == 2
    assert client.post(path + "/import", headers=PREP, json={"rows": [{**rows[0], "amount": "39.001"}]}).status_code == 422
    query = "?start=2026-07-09&end=2026-07-10"
    report = client.get(path + query, headers=READ).json()
    assert report["bank_rows"][0]["original_minor"] == 3900
    assert report["bank_rows"][0]["base_minor"] == 319800
    assert client.get(path + query, headers=OTHER).json()["bank_rows"] == []
    identifiers = [settlement["id"], *legs]
    choice = {"bank_references": ["net-payout"], "journal_ids": identifiers, "allow_mixed_sign": True}
    assert client.post("/bank/match-batches", headers=APPROVER, json=choice).status_code == 409
    residual = client.post(path + "/match-preview", headers=READ,
                           json={**choice, "bank_references": ["other-rate"]}).json()["foreign"]
    assert (residual["residual_original_minor"], residual["residual_inr_minor"], residual["confirmable"]) == (0, 3900, False)
    assert client.post(path + "/match-batches", headers=PREP, json=choice).status_code == 403
    assert client.post(path + "/match-batches", headers=APPROVER,
                       json={**choice, "allow_mixed_sign": False}).status_code == 409
    match = client.post(path + "/match-batches", headers=APPROVER, json=choice)
    assert match.status_code == 201, match.text
    batch = match.json()
    evidence = batch["evidence"]["foreign"]
    assert (evidence["bank_original_minor"], evidence["journal_original_minor"]) == (3900, 3900)
    assert (evidence["residual_original_minor"], evidence["residual_inr_minor"]) == (0, 0)
    assert evidence["bank_rows"][0]["rate"]["source"] == "Synthetic rate table"
    assert sum(row["base_minor"] for row in evidence["cash_journals"]) == 319800
    assert client.post(path + "/match-batches", headers=APPROVER, json=choice).status_code == 409
    reversal = client.post(f"/journals/{settlement['id']}/reverse", headers=PREP, json={"booked": "2026-07-11"}).json()
    token = client.post(f"/runs/{reversal['id']}/approve", headers=APPROVER, json={"digest": reversal["digest"]}).json()["token"]
    assert client.post(f"/runs/{reversal['id']}/execute", headers=APPROVER, json={"token": token}).status_code == 409
    assert client.post("/bank/match-batches/" + batch["id"] + "/release", headers=APPROVER,
                       json={"reason": "Review correction"}).json()["status"] == "released"
    corrected = client.post(f"/runs/{reversal['id']}/execute", headers=APPROVER, json={"token": token})
    assert corrected.status_code == 200, corrected.text
    assert corrected.json()["journal"]["reversal_of"] == settlement["id"]
    assert client.post(path + "/match-batches", headers=APPROVER, json=choice).status_code == 409
