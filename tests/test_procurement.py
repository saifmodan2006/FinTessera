import json
from pathlib import Path

from tests.test_accounting import READ, client, url


def purchase_example():
    path = Path(__file__).parents[1] / "examples/three-way-purchase.json"
    return json.loads(path.read_text(encoding="utf-8"))


def test_purchase_compare_matches_multiple_receipts_without_writing(client):
    path = "/procurement/three-way-match"
    before = client.get("/reports", headers=READ).json()
    assert client.post(path, json=purchase_example()).status_code == 401
    response = client.post(path, headers=READ, json=purchase_example())
    assert response.status_code == 200, response.text
    result = response.json()
    assert result["status"] == "matched"
    assert result["exceptions"] == []
    [line] = result["lines"]
    assert line["received_quantity"] == line["invoiced_quantity"] == 10
    assert line["invoice_net_minor"] == line["ordered_net_minor"] == 1250
    assert line["invoice_variance_minor"] == 0
    assert line["receipts"] == ["GR-30", "GR-31"]
    assert client.get("/reports", headers=READ).json() == before


def test_purchase_compare_separates_quantity_price_amount_and_supplier_issues(client):
    payload = purchase_example()
    payload["receipts"][1]["supplier"] = "Unrelated Supplier"
    payload["invoices"][0].update(quantity=11, unit_minor=130, net_minor=1460)
    response = client.post("/procurement/three-way-match", headers=READ, json=payload)
    assert response.status_code == 200, response.text
    result = response.json()
    assert result["status"] == "review_required"
    assert [issue["code"] for issue in result["exceptions"]] == [
        "order_or_supplier_mismatch", "received_quantity_variance", "invoiced_quantity_variance",
        "invoiced_above_receipts", "unit_price_variance", "invoice_net_mismatch",
    ]
    assert [issue["difference_minor"] for issue in result["exceptions"][-2:]] == [5, 30]
    [line] = result["lines"]
    assert line["received_quantity"] == 4
    assert line["invoice_variance_minor"] == 85


def test_purchase_compare_rejects_duplicate_document_lines(client):
    payload = purchase_example()
    duplicate = {**payload["receipts"][0], "reference": "gr-30"}
    payload["receipts"].append(duplicate)
    response = client.post("/procurement/three-way-match", headers=READ, json=payload)
    assert response.status_code == 422
