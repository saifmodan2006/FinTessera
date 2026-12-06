from concurrent.futures import ThreadPoolExecutor

from tests.test_accounting import PREP, APPROVER, OTHER, READ, approve, client, execute, upload, url


def settle(client, run):
    response = execute(client, run, approve(client, run).json()["token"])
    assert response.status_code == 200, response.text
    return response.json()["journal"]


def payment(client, invoice_id, reference, amount, booked="2026-07-12"):
    return client.post("/payments", headers=PREP, json={"invoice_id": invoice_id, "reference": reference,
                                                        "booked": booked, "amount": amount})


def test_partial_allocation_cutoff_and_payment_reversal(client):
    invoice = upload(client).json()
    journal = settle(client, invoice)
    assert client.get("/invoices", headers=OTHER).json() == []
    assert payment(client, invoice["id"], "EARLY", 100, "2026-07-07").status_code == 409
    prepared = payment(client, invoice["id"], "PART-001", 45045)
    assert prepared.status_code == 201, prepared.text
    paid = settle(client, prepared.json())
    [result] = client.get("/invoices", headers=READ).json()
    assert (result["total"], result["paid"], result["remaining"]) == (125045, 45045, 80000)
    [previous] = client.get("/invoices?through=2026-07-11", headers=READ).json()
    assert previous["paid"] == 0
    reverse = client.post(f"/journals/{journal['id']}/reverse", headers=PREP, json={"booked": "2026-07-13"}).json()
    assert execute(client, reverse, approve(client, reverse).json()["token"]).status_code == 409
    removal = client.post(f"/journals/{paid['id']}/reverse", headers=PREP, json={"booked": "2026-07-13"}).json()
    settle(client, removal)
    assert client.get("/invoices", headers=READ).json()[0]["remaining"] == 125045


def test_concurrent_allocations_recheck_outstanding_at_posting(client):
    invoice = upload(client).json()
    settle(client, invoice)
    requests = []
    for reference in ("PART-A", "PART-B"):
        run = payment(client, invoice["id"], reference, 100000).json()
        requests.append((run, approve(client, run).json()["token"]))
    with ThreadPoolExecutor(max_workers=2) as pool:
        codes = list(pool.map(lambda item: execute(client, *item).status_code, requests))
    assert sorted(codes) == [200, 409]
    assert client.get("/invoices", headers=READ).json()[0]["remaining"] == 25045
