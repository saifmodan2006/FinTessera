from concurrent.futures import ThreadPoolExecutor

from tests.test_accounting import APPROVER, OTHER, PREP, READ, approve, client, execute, url
from tests.test_subledger import settle


def cash(client, label, amount, booked="2026-07-22"):
    lines = ([{"account": "1000", "debit": amount}, {"account": "4000", "credit": amount}] if amount > 0
             else [{"account": "5000", "debit": -amount}, {"account": "1000", "credit": -amount}])
    result = client.post("/runs", headers=PREP, json={"reference": label, "proposal": {
        "booked": booked, "memo": label, "lines": lines,
    }})
    assert result.status_code == 201, result.text
    return settle(client, result.json())["id"]


def test_bounded_many_to_many_match_release_and_reversal(client):
    journals = [cash(client, "Batch cash A", 4000), cash(client, "Batch cash B", 6000)]
    csv = (b"reference,booked,amount,memo\n"
           b"BATCH-A,2026-07-22,30.00,First deposit\nBATCH-B,2026-07-23,70.00,Second deposit\n"
           b"BATCH-NEAR,2026-07-22,40.02,Near match\n"
           b"BATCH-LEGACY,2026-07-23,40.00,Standalone match\n")
    assert client.post("/bank/import", headers={**PREP, "Content-Type": "text/csv"}, content=csv).status_code == 201
    path = "/bank/reconciliation-proposals?reference=batch-a"
    assert client.get(path, headers=OTHER).status_code == 404
    assert client.get(path + "&tolerance_minor=50001", headers=READ).status_code == 422
    found = client.get(path, headers=READ)
    assert found.status_code == 200, found.text
    option = next(item for item in found.json()["proposals"] if len(item["cash_journals"]) == 2)
    assert option["confirmable"] and option["residual_minor"] == 0
    assert {row["reference"] for row in option["bank_rows"]} == {"batch-a", "batch-b"}
    near = client.get("/bank/reconciliation-proposals?reference=batch-near&tolerance_minor=2", headers=READ).json()
    assert any(row["residual_minor"] == 2 and not row["confirmable"] for row in near["proposals"])
    match = "/bank/match-batches"
    selection = {"bank_references": ["BATCH-A", "BATCH-B"], "journal_ids": journals}
    assert client.post(match, headers=PREP, json=selection).status_code == 403
    assert client.post(match, headers=APPROVER, json={
        "bank_references": ["BATCH-NEAR"], "journal_ids": [journals[0]],
    }).status_code == 409
    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(lambda _: client.post(match, headers=APPROVER, json=selection), range(2)))
    assert sorted(response.status_code for response in results) == [201, 409]
    batch = next(response.json() for response in results if response.status_code == 201)
    batch_path = f"{match}/{batch['id']}"
    assert client.get(batch_path, headers=OTHER).status_code == 404
    assert client.get(batch_path, headers=READ).json() == batch
    assert client.get(path, headers=READ).json()["proposals"] == []
    assert client.post("/bank/batch-legacy/match", headers=APPROVER,
                       json={"journal_id": journals[0]}).status_code == 409
    graph = client.get(f"/journals/{journals[0]}/evidence-graph", headers=READ).json()
    assert any(node["id"] == batch["id"] and node["kind"] == "bank_batch" for node in graph["nodes"])
    reversal = client.post(f"/journals/{journals[0]}/reverse", headers=PREP, json={"booked": "2026-07-24"}).json()
    token = approve(client, reversal).json()["token"]
    assert execute(client, reversal, token).status_code == 409
    reason = {"reason": "Incorrect bank transaction grouping"}
    released = client.post(batch_path + "/release", headers=APPROVER, json=reason)
    assert released.json() == {**batch, "status": "released"}
    assert client.post(batch_path + "/release", headers=APPROVER, json=reason).status_code == 409
    assert execute(client, reversal, token).status_code == 200
    assert client.post(match, headers=APPROVER, json=selection).status_code == 409


def test_net_settlement_includes_posted_fee_and_requires_explicit_confirmation(client):
    gross = cash(client, "Web storefront receipts", 12500, "2026-07-20")
    fee = cash(client, "Web storefront bank charge", -550, "2026-07-24")
    raw = b"reference,booked,amount,memo\nNET-001,2026-07-25,119.50,Web storefront payout\n"
    assert client.post("/bank/import", headers={**PREP, "Content-Type": "text/csv"}, content=raw).status_code == 201
    query = "/bank/reconciliation-proposals?reference=net-001"
    assert client.get(query, headers=READ).json()["proposals"] == []
    assert client.get(query + "&date_window_days=5", headers=READ).json()["proposals"] == []
    assert client.get(query + "&allow_mixed_sign=true", headers=READ).json()["proposals"] == []
    found = client.get(query + "&allow_mixed_sign=true&date_window_days=5", headers=READ)
    assert found.status_code == 200, found.text
    [item] = found.json()["proposals"]
    assert item["bank_net_minor"] == item["cash_net_minor"] == 11950
    assert item["confirmable"] and item["mixed_sign"] and item["date_span_days"] == 5
    payload = {"bank_references": ["net-001"], "journal_ids": [gross, fee], "date_window_days": 5}
    path = "/bank/match-batches"
    assert client.post(path, headers=APPROVER, json=payload).status_code == 409
    payload["allow_mixed_sign"] = True
    assert client.post(path, headers=PREP, json=payload).status_code == 403
    accepted = client.post(path, headers=APPROVER, json=payload)
    assert accepted.status_code == 201, accepted.text
    assert accepted.json()["evidence"]["cash_net_minor"] == 11950
    assert client.post(path, headers=APPROVER, json=payload).status_code == 409


def test_legacy_match_must_be_released_before_reversal_and_cannot_reuse_reversed_cash(client):
    journal_id = cash(client, "Legacy reconciliation release", 1900)
    raw = b"reference,booked,amount,memo\nLEGACY-ROW,2026-07-22,19.00,Legacy deposit\n"
    assert client.post("/bank/import", headers={**PREP, "Content-Type": "text/csv"}, content=raw).status_code == 201
    matching = "/bank/legacy-row/match"
    selection = {"journal_id": journal_id}
    assert client.post(matching, headers=APPROVER, json=selection).status_code == 200
    reversal = client.post(f"/journals/{journal_id}/reverse", headers=PREP, json={"booked": "2026-07-24"}).json()
    token = approve(client, reversal).json()["token"]
    assert execute(client, reversal, token).status_code == 409
    reason = {"reason": "Undo incorrect match"}
    path = "/bank/release-match?reference=legacy-row"
    assert client.post(path, headers=PREP, json=reason).status_code == 403
    assert client.post(path, headers=APPROVER, json=reason).json()["journal_ids"] == [journal_id]
    assert execute(client, reversal, token).status_code == 200
    row = next(entry for entry in client.get("/bank", headers=READ).json() if entry["reference"] == "legacy-row")
    assert row["status"] == "Unmatched"
    assert client.post(matching, headers=APPROVER, json=selection).status_code == 409
    assert any(event["action"] == "bank_match_released" and event["detail"]["reason"] == reason["reason"]
               for event in client.get("/evidence", headers=READ).json())
