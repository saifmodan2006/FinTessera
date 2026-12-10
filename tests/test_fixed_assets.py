from argparse import Namespace
from concurrent.futures import ThreadPoolExecutor
from datetime import date

from fastapi.testclient import TestClient

from fintessera import fixed_assets
from fintessera.api import create_app
from fintessera.cli import provision
from fintessera.db import database, migrate
from fintessera.models import Period
from tests.test_access_preview import bearer
from tests.test_accounting import url

ASSET = {"reference": "MACHINE-01", "name": "Synthetic machine", "category": "equipment", "acquired": "2026-04-01",
         "available": "2026-04-01", "cost_minor": 12_000_000, "residual_minor": 1_200_000, "life_years": 5,
         "method": "straight_line", "location": "Original workshop"}
CATEGORY = {"code": "equipment", "name": "Equipment", "cost": "1500", "accumulated": "1590",
            "depreciation": "5110", "disposal_loss": "5101", "disposal_gain": "4110"}


def credentials(db, name):
    result = provision(db, Namespace(name=name, start=date(2026, 1, 1), end=date(2032, 12, 31)))
    return result["workspace"], [bearer(result["credentials"][role]) for role in ("preparer", "approver", "reader")]


def post(api, draft, approver):
    assert draft.status_code == 201, draft.text
    run = draft.json()
    approval = api.post(f"/runs/{run['id']}/approve", headers=approver, json={"digest": run["digest"]})
    assert approval.status_code == 200, approval.text
    token = approval.json()["token"]
    posted = api.post(f"/runs/{run['id']}/execute", headers=approver, json={"token": token})
    assert posted.status_code == 200, posted.text
    assert posted.json()["status"] == "verified"
    return posted.json()["journal"]


def test_asset_full_year_disposal_reversal_and_history(url):
    engine, sessions = database(url)
    migrate(engine)
    with sessions.begin() as db:
        tenant, (preparer, approver, reader) = credentials(db, "Fixed asset fixture")
        _, (_, _, other) = credentials(db, "Separate company")
    with TestClient(create_app(url)) as api:
        assert api.post("/assets/categories", headers=reader, json=CATEGORY).status_code == 403
        assert api.post("/assets/categories", headers=preparer, json=CATEGORY).status_code == 201
        asset = api.post("/assets", headers=preparer, json=ASSET).json()
        assert api.post("/assets", headers=preparer, json={**ASSET, "reference": "machine-01"}).status_code == 409
        path = f"/assets/{asset['id']}"
        schedule_path = path + "/schedule?through=2027-03-31"
        assert api.get(schedule_path, headers=other).status_code == 404

        def draft(action, booked, reference, **fields):
            return api.post(path + "/drafts", headers=preparer,
                            json={"action": action, "booked": booked, "reference": reference, **fields})

        acquisition = draft("capitalize", "2026-04-01", "CAP-1", offset_account="1000")
        run = acquisition.json()
        assert api.post(f"/runs/{run['id']}/approve", headers=preparer, json={"digest": run["digest"]}).status_code == 403
        opening = post(api, acquisition, approver)
        assert opening["lines"] == [{"account": "1500", "debit": 12_000_000, "credit": 0},
                                    {"account": "1000", "debit": 0, "credit": 12_000_000}]
        preview = api.get(schedule_path, headers=reader).json()
        assert preview["depreciation_due_minor"] == 2_160_000
        assert preview["projected_schedule"][0] == {
            "start": "2026-04-01", "end": "2027-03-31", "planned_minor": 2_160_000,
        }

        with ThreadPoolExecutor(2) as pool:
            proposals = list(pool.map(lambda suffix: draft("depreciate", "2027-03-31", f"DEP-{suffix}"), ("A", "B")))
        assert sorted(item.status_code for item in proposals) == [201, 409]
        dep = post(api, next(item for item in proposals if item.status_code == 201), approver)
        assert dep["lines"][1] == {"account": "1590", "debit": 0, "credit": 2_160_000}
        assert draft("depreciate", "2027-03-31", "DUP-DEP").status_code == 409
        historical = api.get("/assets?through=2027-03-31", headers=reader).json()
        assert historical["status"] == "matched"
        assert historical["assets"][0]["book_value_minor"] == 9_840_000
        assert historical["controls"] == [
            {"account": "1500", "register_minor": 12_000_000, "ledger_minor": 12_000_000, "difference_minor": 0},
            {"account": "1590", "register_minor": -2_160_000, "ledger_minor": -2_160_000, "difference_minor": 0},
        ]
        assert api.post(path + "/transfers", headers=preparer, json={
            "reference": "MOVE-001", "booked": "2027-03-31", "location": "Second workshop"}).status_code == 201
        manual = {"reference": "MANUAL-FA", "proposal": {"booked": "2027-03-31", "memo": "Manual asset",
                  "lines": [{"account": "1500", "debit": 1}, {"account": "1000", "credit": 1}]}}
        assert api.post("/runs", headers=preparer, json=manual).status_code == 409
        assert draft("dispose", "2027-04-01", "TOO-EARLY", offset_account="1000", proceeds_minor=9_000_000).status_code == 409
        disposal = post(api, draft("dispose", "2027-03-31", "SALE-1", offset_account="1000",
                                  proceeds_minor=9_000_000), approver)
        assert disposal["lines"] == [
            {"account": "1500", "debit": 0, "credit": 12_000_000},
            {"account": "1590", "debit": 2_160_000, "credit": 0},
            {"account": "1000", "debit": 9_000_000, "credit": 0},
            {"account": "5101", "debit": 840_000, "credit": 0},
        ]
        reversed_sale = api.post(f"/journals/{disposal['id']}/reverse", headers=preparer, json={"booked": "2027-04-01"})
        correction = post(api, reversed_sale, approver)
        assert correction["reversal_of"] == disposal["id"]
        during = api.get("/assets?through=2027-03-31", headers=reader).json()["assets"][0]
        after_report = api.get("/assets?through=2027-04-01", headers=reader).json()
        after = after_report["assets"][0]
        assert (during["status"], during["book_value_minor"]) == ("disposed", 0)
        assert (after["status"], after["book_value_minor"], after["location"]) == ("active", 9_840_000, "Second workshop")
        assert after_report["status"] == "matched"
        assert api.get(f"/journals/{dep['id']}/verification", headers=reader).json()["status"] == "verified"
        with sessions.begin() as db:
            db.get(Period, (tenant, date(2026, 1, 1))).locked = True
        assert draft("depreciate", "2027-04-01", "LOCKED").status_code == 409
    engine.dispose()


def test_partial_period_and_reducing_balance_reach_residual_exactly():
    straight = fixed_assets.AssetInput.model_validate(ASSET)
    assert fixed_assets.allowed_depreciation(straight, date(2026, 4, 30)) == 177534
    assert fixed_assets.allowed_depreciation(straight, date(2031, 4, 1)) == 10_800_000
    reducing = fixed_assets.AssetInput.model_validate({**ASSET, "method": "reducing_balance", "annual_rate_bps": 2000})
    assert [value for _, _, value in fixed_assets.schedule(reducing)] == [
        2_400_000, 1_920_000, 1_536_000, 1_228_800, 3_715_200,
    ]
    assert fixed_assets.allowed_depreciation(reducing, date(2040, 1, 1)) == 10_800_000
