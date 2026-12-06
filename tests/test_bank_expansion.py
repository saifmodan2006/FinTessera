from pathlib import Path

from tests.test_accounting import PREP, APPROVER, READ, client, url
from tests.test_subledger import settle


def test_ofx_signed_values_and_account_scope(client):
    raw = (Path(__file__).parents[1] / "fixtures/bank-inr.ofx").read_bytes()
    headers = {**PREP, "Content-Type": "application/x-ofx"}
    route = "/bank/import"
    result = client.post(route, headers=headers, content=raw)
    assert result.status_code == 201, result.text
    assert result.json()["inserted"] == 1
    assert client.post(route, headers=headers, content=raw).json()["duplicates"] == 1
    [row] = [row for row in client.get("/bank", headers=READ).json() if row["reference"].startswith("ofx:")]
    assert row["amount"] == -32150
    assert client.post(route, headers=headers, content=raw.replace(b"10402", b"99999")).status_code == 409
    assert client.post(route, headers=headers, content=raw.replace(b"INR", b"USD")).status_code == 422


def test_grouped_match_reserves_both_cash_entries(client):
    ids = []
    for reference, amount in (("G-A", 4000), ("G-B", 7000)):
        prepared = client.post("/runs", headers=PREP, json={"reference": reference,
            "proposal": {"booked": "2026-07-14", "memo": reference, "lines": [
                {"account": "1000", "debit": amount}, {"account": "1100", "credit": amount}]}})
        ids.append(settle(client, prepared.json())["id"])
    raw = b"reference,booked,amount,memo\nGROUP-X,2026-07-14,110.00,Combined receipt\nGROUP-Y,2026-07-14,40.00,Competing receipt\n"
    assert client.post("/bank/import", headers={**PREP, "Content-Type": "text/csv"},
                       content=raw).status_code == 201
    rows = {row["reference"]: row for row in client.get("/bank", headers=READ).json()}
    [suggestion] = rows["group-x"]["groups"]
    assert set(suggestion["journal_ids"]) == set(ids)
    assert rows["group-y"]["suggestions"][0]["journal_id"] == ids[0]
    path = "/bank/group-x/group-match"
    assert client.post(path, headers=PREP, json={"journal_ids": ids}).status_code == 403
    assert client.post(path, headers=APPROVER, json={"journal_ids": ids}).status_code == 200
    assert client.post(path, headers=APPROVER, json={"journal_ids": ids}).status_code == 409
    assert client.post("/bank/group-y/match", headers=APPROVER, json={"journal_id": ids[0]}).status_code == 409
