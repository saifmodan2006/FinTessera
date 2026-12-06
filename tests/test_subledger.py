from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta

from tests.test_accounting import PREP, APPROVER, OTHER, READ, SAMPLE, approve, client, execute, upload, url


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


def test_aging_uses_posted_open_balances_and_due_date_boundaries(client):
    cutoff = date(2026, 10, 8)
    endpoint = f"/invoices/aging?direction=purchase&as_of={cutoff}"
    cases = [(-1, 100), (0, 200), (1, 300), (30, 400), (31, 500), (60, 600),
             (61, 700), (90, 800), (91, 900), (None, 1000)]
    purchases = []
    for index, (days_overdue, amount) in enumerate(cases):
        payload = {**SAMPLE, "number": f"AGE-{index}", "total": str(amount // 100),
                   "party": "Synthetic Supplier" if index % 2 else "synthetic supplier"}
        if days_overdue is not None:
            payload["due"] = str(cutoff - timedelta(days=days_overdue))
        response = client.post("/documents/invoice", headers=PREP, json=payload)
        assert response.status_code == 201, response.text
        purchases.append(response.json())
        settle(client, purchases[-1])
    sale = client.post("/documents/invoice", headers=PREP,
                       json={**SAMPLE, "number": "AGE-SALE", "direction": "sale", "total": "10.01"}).json()
    settle(client, sale)
    prepared = payment(client, purchases[8]["id"], "AGING-PAY", 100).json()
    paid = settle(client, prepared)
    future = client.post("/documents/invoice", headers=PREP,
                         json={**SAMPLE, "number": "AGE-FUTURE", "booked": "2026-10-09"}).json()
    settle(client, future)

    response = client.get(endpoint, headers=READ)
    assert response.status_code == 200, response.text
    report = response.json()
    expected = {"current": 300, "overdue_1_30": 700, "overdue_31_60": 1100, "overdue_61_90": 1500,
                "overdue_91_plus": 800, "unknown_due": 1000, "outstanding_minor": 5400, "invoice_count": 10}
    assert {key: report[key] for key in expected} == expected
    assert len(report["parties"]) == 1
    assert {key: report["parties"][0][key] for key in expected} == expected
    assert client.get(endpoint, headers=OTHER).json()["outstanding_minor"] == 0
    assert client.get(endpoint).status_code == 401
    sales = client.get(f"/invoices/aging?direction=sale&as_of={cutoff}", headers=READ).json()
    assert sales["unknown_due"] == sales["outstanding_minor"] == 1001
    removal = client.post(f"/journals/{paid['id']}/reverse", headers=PREP, json={"booked": "2026-10-08"}).json()
    settle(client, removal)
    assert client.get(endpoint, headers=READ).json()["overdue_91_plus"] == 900
    assert client.get(endpoint.replace("2026-10-08", "2026-10-07"), headers=READ).json()["outstanding_minor"] == 5400
