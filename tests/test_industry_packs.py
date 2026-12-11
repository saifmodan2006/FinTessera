from pathlib import Path
import json

import pytest

from tests.test_accounting import APPROVER, PREP, READ, approve, client, url
from tests.test_fx_settlement import post


PACKS = Path(__file__).parents[1] / "industry-packs"


@pytest.mark.parametrize("pack", ["accounting-firm", "retail"])
def test_industry_pack_installs_prepares_and_stops_for_independent_close_review(client, pack):
    root = PACKS / pack
    manifest = json.loads((root / "manifest.json").read_text())
    bundle = json.loads((root / manifest["workflow"]).read_text())
    assert manifest["version"] == "0.1.0"
    assert (root / manifest["skill"]).is_file()
    baseline = client.get("/reports", headers=READ).json()
    if pack == "retail":
        assert client.post("/inventory/products", headers=PREP, json={
            "sku": "retail-lamp", "name": "Retail lamp", "unit": "each", "quantity_digits": 0,
            "control": "1390", "cogs": "5290", "variance": "5291",
        }).status_code == 201
        assert client.post("/inventory/warehouses", headers=PREP, json={"code": "retail", "name": "Retail store"}).status_code == 201
        for action, qty, reference, extra in (
            ("opening", 10, "RETAIL-OPEN", {"amount_minor": 100000, "offset_account": "3000"}),
            ("purchase", 10, "RETAIL-RECEIPT", {"amount_minor": 140000, "offset_account": "1000"}),
            ("issue", 5, "RETAIL-ISSUE", {}),
        ):
            post(client, client.post("/inventory/products/retail-lamp/drafts", headers=PREP, json={
                "action": action, "booked": "2026-07-01", "warehouse": "retail",
                "quantity_units": qty, "reference": reference, **extra,
            }))
        post(client, client.post("/documents/invoice", headers=PREP, json={
            "direction": "sale", "number": "RETAIL-SALE", "booked": "2026-07-01",
            "party": "Synthetic retail customer", "currency": "INR", "total": "900.00",
        }))
        post(client, client.post("/documents/invoice", headers=PREP, json={
            "direction": "purchase", "number": "RETAIL-FREIGHT", "booked": "2026-07-01",
            "party": "Synthetic retail supplier", "currency": "INR", "total": "400.00",
        }))
    install = client.post("/workflows/" + manifest["slug"] + "/import", headers=PREP,
                          json={"expected_version": 0, "bundle": bundle})
    assert install.status_code == 201, install.text
    create = client.post("/workflows/" + manifest["slug"] + "/1/start", headers=PREP, content=b"")
    assert create.status_code == 201, create.text
    path = "/workflow-runs/" + create.json()["id"]
    ledger = client.get("/reports", headers=READ).json()
    prepared = client.post(path + "/advance", headers=PREP, json={"checkpoint": 0})
    assert prepared.status_code == 200, prepared.text
    package = client.get(path + "/close-package", headers=READ).json()
    assert package["status"] == "awaiting_review"
    packet = package["packet"]
    if pack == "accounting-firm":
        assert packet["exceptions"]["missing_expected_invoices"] == 1
    else:
        [item] = packet["inventory"]["products"]
        assert item["quantity_units"] == 15 and item["stock_value_minor"] == 180000
        assert ledger["liability"] - baseline["liability"] == 40000
        assert ledger["revenue"] - baseline["revenue"] == 90000
        assert ledger["expense"] - baseline["expense"] == 100000
        assert next(row["debit"] for row in ledger["accounts"] if row["code"] == "5290") == 60000
    assert client.post(path + "/advance", headers=PREP, json={"checkpoint": 1}).status_code == 403
    reviewed = client.post(path + "/advance", headers=APPROVER, json={"checkpoint": 1})
    assert reviewed.status_code == 200, reviewed.text
    assert client.get(path + "/close-package", headers=READ).json()["status"] == "completed"
    assert client.get("/reports", headers=READ).json() == ledger

