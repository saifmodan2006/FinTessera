from tests.test_accounting import OTHER, PREP, READ, client, url
from tests.test_fx_settlement import post


REVIEW = "/commerce/shopify/review"
REPORT = (
    "Name,Currency,Financial Status,Subtotal,Shipping,Taxes,Total,Discount Amount,Lineitem quantity,Lineitem SKU,Email\n"
    "#1001,INR,paid,900,50,50,1000,100,1,SKU-01,synthetic@example.invalid\n"
    "#1001,,,,,,,,2,SKU-02,\n"
    "#1002,INR,pending,200,0,0,200,0,1,,\n"
)


def test_shopify_order_review_compares_posted_invoice_without_double_counting(client):
    run, journal = post(client, client.post("/documents/invoice", headers=PREP, json={
        "direction": "sale", "number": "SHOPIFY-1001", "booked": "2026-07-02",
        "party": "Synthetic Shopify customer", "currency": "INR", "total": "1000.00",
    }))
    payload = {"csv_text": REPORT, "invoices": {"#1001": run["id"]}, "through": "2026-07-31"}
    before = client.get("/reports", headers=READ).json()
    seen = client.post(REVIEW, headers=READ, json=payload)
    assert seen.status_code == 200, seen.text
    result = seen.json()
    assert result["order_total_minor"] == 120000
    assert "synthetic@example.invalid" not in seen.text
    sale, pending = result["orders"]
    assert sale["invoice_status"] == "matched" and sale["invoice"]["journal_id"] == journal["id"]
    assert (sale["discount_minor"], sale["shipping_minor"], sale["tax_minor"]) == (10000, 5000, 5000)
    assert sale["lines"] == [{"sku": "SKU-01", "quantity_units": 1}, {"sku": "SKU-02", "quantity_units": 2}]
    assert pending["invoice_status"] == "missing_invoice" and pending["missing_sku_lines"] == 1
    difference = client.post(REVIEW, headers=READ, json={**payload, "csv_text": REPORT.replace("1000,100", "1001,100")})
    assert difference.json()["orders"][0]["invoice_difference_minor"] == 100
    denied = client.post(REVIEW, headers=OTHER, json=payload).json()["orders"][0]
    assert denied["invoice_status"] == "invoice_unavailable" and "invoice" not in denied
    earlier = client.post(REVIEW, headers=READ, json={**payload, "through": "2026-07-01"})
    assert earlier.json()["orders"][0]["invoice_status"] == "invoice_unavailable"
    duplicate = {**payload, "invoices": {"#1001": run["id"], "#1002": run["id"]}}
    assert client.post(REVIEW, headers=READ, json=duplicate).status_code == 422
    assert client.get("/reports", headers=READ).json() == before


def test_shopify_rejects_duplicate_order_headers_and_detached_items(client):
    fields, first, extra, second = REPORT.splitlines()
    for rows in ([fields, first, first], [fields, extra, second]):
        result = client.post(REVIEW, headers=READ, json={"csv_text": "\n".join(rows), "through": "2026-07-31"})
        assert result.status_code == 422, result.text


def test_shopify_matches_posted_stock_issues_and_detects_reversal(client):
    setup = {"sku": "lamp", "name": "Synthetic lamp", "unit": "each", "quantity_digits": 0,
             "control": "1330", "cogs": "5230", "variance": "5231"}
    assert client.post("/inventory/products", headers=PREP, json=setup).status_code == 201
    assert client.post("/inventory/warehouses", headers=PREP, json={"code": "shop", "name": "Shop"}).status_code == 201
    route = "/inventory/products/lamp/drafts"
    for action, quantity, reference, extra in (
        ("opening", 10, "shop-open", {"amount_minor": 100000, "offset_account": "3000"}),
        ("issue", 1, "shop-issue", {}),
    ):
        run, journal = post(client, client.post(route, headers=PREP, json={
            "action": action, "quantity_units": quantity, "reference": reference,
            "warehouse": "shop", "booked": "2026-07-02", **extra,
        }))
    report = REPORT.replace("SKU-01", "LAMP").replace("#1001,,,,,,,,2,SKU-02,\n", "")
    payload = {"csv_text": report, "through": "2026-07-31", "sku_mapping": {"LAMP": "lamp"},
               "stock_issues": {"#1001": [journal["id"]]}}
    result = client.post(REVIEW, headers=READ, json=payload)
    assert result.status_code == 200, result.text
    match = result.json()["orders"][0]["inventory"]
    assert match["status"] == "matched" and match["cogs_minor"] == 10000
    assert match["issues"][0]["journal_id"] == journal["id"]
    assert client.post(REVIEW, headers=OTHER, json=payload).json()["orders"][0]["inventory"]["status"] == "unavailable"
    duplicate = {**payload, "stock_issues": {"#1001": [journal["id"]], "#1002": [journal["id"]]}}
    assert client.post(REVIEW, headers=READ, json=duplicate).status_code == 422
    mismatch = {**payload, "csv_text": report.replace("1,LAMP", "2,LAMP")}
    assert client.post(REVIEW, headers=READ, json=mismatch).json()["orders"][0]["inventory"]["status"] == "quantity_difference"
    reversal = client.post(f"/journals/{journal['id']}/reverse", headers=PREP, json={"booked": "2026-07-03"})
    post(client, reversal)
    assert client.post(REVIEW, headers=READ, json=payload).json()["orders"][0]["inventory"]["status"] == "unavailable"
