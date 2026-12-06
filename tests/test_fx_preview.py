from tests.test_accounting import PREP, APPROVER, OTHER, READ, approve, client, execute, url


def test_foreign_invoice_exact_rounding_scope_and_posting(client):
    rate = {"booked": "2026-07-08", "currency": "USD", "inr_per_unit": "84.005",
            "source": "Synthetic FX acceptance rate"}
    quote = {"booked": rate["booked"], "currency": "USD", "amount": "1.00"}
    assert client.post("/fx/rates", headers=PREP, json=rate).status_code == 403
    assert client.post("/fx/rates", headers=APPROVER, json=rate).status_code == 201
    assert client.post("/fx/rates", headers=APPROVER, json={**rate, "inr_per_unit": "90"}).status_code == 409
    assert client.post("/fx/quote", headers=OTHER, json=quote).status_code == 404
    assert client.post("/fx/quote", headers=READ, json={**quote, "booked": "2026-07-09"}).status_code == 404
    assert client.post("/fx/quote", headers=READ, json={**quote, "amount": "1.001"}).status_code == 422
    assert client.post("/fx/quote", headers=READ, json=quote).json()["base_minor"] == 8400
    response = client.post("/fx/invoices", headers=PREP, json={**quote, "direction": "purchase",
                          "number": "FX-001", "party": "Fixture vendor"})
    assert response.status_code == 201, response.text
    run = response.json()
    assert run["proposal"]["lines"][0]["debit"] == 8400
    assert run["evidence"]["fx"]["original_minor"] == 100
    result = execute(client, run, approve(client, run).json()["token"]).json()
    assert result["status"] == "verified"
    assert result["source_evidence"]["fx"]["base_minor"] == 8400
    invoice = next(row for row in client.get("/invoices", headers=READ).json() if row["id"] == run["id"])
    assert invoice["remaining"] == 8400


def test_zero_and_three_decimal_currencies(client):
    for code, rate in (("JPY", "0.55"), ("BHD", "220.125")):
        data = {"booked": "2026-07-08", "currency": code, "inr_per_unit": rate, "source": "Synthetic rates"}
        assert client.post("/fx/rates", headers=APPROVER, json=data).status_code == 201
    route = "/fx/quote"
    assert client.post(route, headers=READ, json={"booked": "2026-07-08", "currency": "JPY",
                                                "amount": "50"}).json()["base_minor"] == 2750
    assert client.post(route, headers=READ, json={"booked": "2026-07-08", "currency": "JPY",
                                                "amount": "50.0"}).status_code == 422
    assert client.post(route, headers=READ, json={"booked": "2026-07-08", "currency": "BHD",
                                                "amount": "1.001"}).json()["original_minor"] == 1001
