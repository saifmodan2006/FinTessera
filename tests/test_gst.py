from tests.test_accounting import client, url, READ


SAMPLE = {"supplier_gstin": "27ABCDE1234F1Z5", "invoice_number": "R/01", "invoice_date": "2026-07-08",
          "taxable_minor": 100000, "tax_minor": 18000}


def test_gstr2b_compares_normalized_extracts_without_writing(client):
    baseline = client.get("/reports", headers=READ).json()
    books = [SAMPLE, {**SAMPLE, "invoice_number": "R-02"}, {**SAMPLE, "invoice_number": "R-03"},
             {**SAMPLE, "invoice_number": "R-04"}, {**SAMPLE, "invoice_number": "r-04"}]
    statement = [{**SAMPLE, "invoice_number": "r/01", "supplier_gstin": "27abcde1234f1z5"},
                 {**SAMPLE, "invoice_number": "R-02", "tax_minor": 18001},
                 {**SAMPLE, "invoice_number": "R-04"}, {**SAMPLE, "invoice_number": "R/09"}]
    result = client.post("/gst/compare", headers=READ, json={"purchases": books, "gstr2b": statement})
    assert result.status_code == 200, result.text
    assert result.json()["summary"] == {
        "matched": 1, "discrepancy": 1, "books_only": 1, "statement_only": 1, "duplicate": 1}
    decision = next(item for item in result.json()["entries"] if item["status"] == "discrepancy")
    assert decision["differences"] == ["tax_minor"]
    assert client.get("/reports", headers=READ).json() == baseline


def test_gstr2b_rejects_unbounded_precision_and_requires_authentication(client):
    path = "/gst/compare"
    assert client.post(path, json={"purchases": [], "gstr2b": []}).status_code == 401
    invalid = {**SAMPLE, "tax_minor": 180.01}
    assert client.post(path, headers=READ, json={"purchases": [invalid], "gstr2b": []}).status_code == 422
