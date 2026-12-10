from concurrent.futures import ThreadPoolExecutor
from datetime import date

from fastapi.testclient import TestClient

from fintessera.api import create_app
from fintessera.db import database, migrate
from fintessera.models import Period
from tests.test_accounting import url
from tests.test_fixed_assets import credentials, post


def test_inventory_exact_moving_average_returns_transfer_and_reversal(url):
    engine, sessions = database(url)
    migrate(engine)
    with sessions.begin() as db:
        tenant, (preparer, approver, reader) = credentials(db, "Synthetic stock fixture")
        _, (_, _, other) = credentials(db, "Unrelated stock fixture")
    with TestClient(create_app(url)) as api:
        setup = {"sku": "item1", "name": "Synthetic item", "unit": "each", "quantity_digits": 0,
                 "control": "1300", "cogs": "5200", "variance": "5201"}
        assert api.post("/inventory/products", headers=reader, json=setup).status_code == 403
        assert api.post("/inventory/products", headers=preparer, json=setup).status_code == 201
        for code in ("main", "overflow"):
            assert api.post("/inventory/warehouses", headers=preparer, json={"code": code, "name": code}).status_code == 201
        route = "/inventory/products/item1"

        def draft(action, booked, qty, reference, **fields):
            payload = {"action": action, "booked": booked, "warehouse": "main", "quantity_units": qty,
                       "reference": reference, **fields}
            return api.post(route + "/drafts", headers=preparer, json=payload)

        def valuation(through):
            response = api.get(f"/inventory?through={through}&sku=item1", headers=reader)
            assert response.status_code == 200, response.text
            data = response.json()
            assert data["status"] == "matched"
            [item] = data["products"]
            return item

        post(api, draft("opening", "2026-04-01", 10, "OPEN-1", amount_minor=100_000, offset_account="3000"), approver)
        purchase = post(api, draft("purchase", "2026-04-02", 10, "PUR-1", amount_minor=140_000, offset_account="1000"), approver)
        assert draft("issue", "2026-04-01", 1, "BACKDATED").status_code == 409
        assert draft("issue", "2026-04-03", 21, "NEGATIVE").status_code == 409
        with ThreadPoolExecutor(2) as pool:
            prepared = list(pool.map(lambda ref: draft("issue", "2026-04-03", 5, ref), ["ISS-1", "ISS-2"]))
        assert sorted(item.status_code for item in prepared) == [201, 409]
        issue = post(api, next(item for item in prepared if item.status_code == 201), approver)
        assert issue["lines"] == [
            {"account": "1300", "debit": 0, "credit": 60_000},
            {"account": "5200", "debit": 60_000, "credit": 0},
        ]
        expected = valuation("2026-04-03")
        assert (expected["quantity_units"], expected["stock_value_minor"], expected["ledger_value_minor"]) == (15, 180_000, 180_000)
        assert api.get("/inventory?through=2026-04-03&sku=item1", headers=other).status_code == 404
        assert api.post(route + "/transfers", headers=preparer, json={
            "warehouse": "main", "destination": "overflow", "quantity_units": 3,
            "reference": "TRANSFER-1", "booked": "2026-04-04",
        }).status_code == 201
        assert valuation("2026-04-04")["warehouses"] == {"main": 12, "overflow": 3}
        assert draft("sales_return", "2026-04-05", 6, "EXCESS", source_journal=issue["id"]).status_code == 409
        returned = post(api, draft("sales_return", "2026-04-05", 2, "SR-1", source_journal=issue["id"]), approver)
        assert returned["lines"] == [{"account": "1300", "debit": 24_000, "credit": 0},
                                     {"account": "5200", "debit": 0, "credit": 24_000}]
        rejected = draft("purchase_return", "2026-04-05", 2, "WRONG-SOURCE",
                         source_journal=issue["id"], offset_account="1000")
        assert rejected.status_code == 404
        vendor = post(api, draft("purchase_return", "2026-04-06", 2, "PR-1",
                                 source_journal=purchase["id"], offset_account="1000"), approver)
        assert vendor["lines"] == [{"account": "1300", "debit": 0, "credit": 24_000},
                                   {"account": "1000", "debit": 28_000, "credit": 0},
                                   {"account": "5201", "debit": 0, "credit": 4_000}]
        reversal = api.post(f"/journals/{vendor['id']}/reverse", headers=preparer, json={"booked": "2026-04-07"})
        correction = post(api, reversal, approver)
        assert correction["reversal_of"] == vendor["id"]
        historically = valuation("2026-04-06")
        restored = valuation("2026-04-07")
        assert (historically["quantity_units"], historically["stock_value_minor"]) == (15, 180_000)
        assert (restored["quantity_units"], restored["stock_value_minor"]) == (17, 204_000)
        assert valuation("2026-04-03") == expected
        assert api.get(f"/journals/{issue['id']}/verification", headers=reader).json()["status"] == "verified"
        with sessions.begin() as db:
            db.get(Period, (tenant, date(2026, 1, 1))).locked = True
        assert draft("adjust_out", "2026-04-08", 1, "LOCKED").status_code == 409
    engine.dispose()
