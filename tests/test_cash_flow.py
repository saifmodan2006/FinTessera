from argparse import Namespace
from datetime import date

from fastapi.testclient import TestClient

from fintessera import access, ledger
from fintessera.api import create_app
from fintessera.cli import provision
from fintessera.db import database, migrate
from fintessera.models import Account
from fintessera.schemas import Proposal
from tests.test_access_preview import bearer
from tests.test_accounting import url


def post(db, tenant, drafts):
    preparer = access.Principal(tenant, "fixture-preparer", "preparer", "", "fixture", "accountant")
    approver = access.Principal(tenant, "fixture-approver", "approver", "", "fixture", "approver")
    posted = {}
    for name, booked, debit, credit, amount in drafts:
        proposal = Proposal(booked=booked, memo=name,
                            lines=[{"account": debit, "debit": amount}, {"account": credit, "credit": amount}])
        run = ledger.prepare(db, preparer, name, proposal, {"kind": "fixture"})
        token, _ = ledger.approve(db, approver, run.id, run.digest)
        posted[name] = ledger.execute(db, approver, run.id, token)["journal"]["id"]
    reversal = ledger.reverse(db, preparer, posted["refund"], date(2026, 7, 20))
    token, _ = ledger.approve(db, approver, reversal.id, reversal.digest)
    posted["reversal"] = ledger.execute(db, approver, reversal.id, token)["journal"]["id"]
    return posted


def test_direct_method_reconciles_posted_journals_and_surfaces_unmapped_cash(url):
    engine, sessions = database(url)
    migrate(engine)
    with sessions.begin() as db:
        settings = Namespace(name="Cash flow synthetic company", start=date(2026, 1, 1), end=date(2026, 12, 31))
        home = provision(db, settings)
        outside = provision(db, settings)
        tenant = home["workspace"]
        db.add_all(Account(tenant=tenant, code=code, name=name, kind=kind) for code, name, kind in [
            ("1010", "Savings", "asset"), ("1500", "Equipment", "asset"),
            ("2200", "Bank borrowing", "liability"), ("5100", "Unclassified expenses", "expense"),
        ])
        posted = post(db, tenant, [
            ("opening", "2026-06-30", "1000", "3000", 100000),
            ("receipt", "2026-07-01", "1000", "4000", 40000),
            ("bank fee", "2026-07-02", "5000", "1000", 1000),
            ("asset purchase", "2026-07-03", "1500", "1000", 20000),
            ("bank financing", "2026-07-10", "1000", "2200", 30000),
            ("transfer", "2026-07-11", "1010", "1000", 10000),
            ("refund", "2026-07-12", "4000", "1000", 5000),
            ("unknown payment", "2026-07-13", "5100", "1000", 3000),
            ("noncash invoice", "2026-07-14", "1100", "4000", 25000),
            ("after cutoff", "2026-08-01", "1000", "4000", 999),
        ])
    reader, preparer = [bearer(home["credentials"][role]) for role in ("reader", "preparer")]
    policy_path = "/reports/cash-flow/policies"
    report_path = "/reports/cash-flow?start=2026-07-01&end=2026-07-31"
    rules = {"cash_accounts": ["1000", "1010"], "account_activity": {
        "4000": "operating", "5000": "operating", "1500": "investing", "2200": "financing", "3000": "financing"}}
    with TestClient(create_app(url)) as api:
        assert api.put(policy_path, headers=reader, json={"expected_version": 0, "rules": rules}).status_code == 403
        response = api.put(policy_path, headers=preparer, json={"expected_version": 0, "rules": rules})
        assert response.status_code == 201, response.text
        report = api.get(report_path, headers=reader).json()
        assert report["status"] == "needs_review"
        assert report["opening_cash_minor"] == 100000
        assert report["closing_cash_minor"] == 146000
        assert report["net_movement_minor"] == 46000
        assert report["activity_minor"] == {"operating": 39000, "investing": -20000, "financing": 30000}
        assert report["unclassified_minor"] == -3000
        assert [item["journal_id"] for item in report["opening_evidence"]] == [posted["opening"]]
        assert [item["journal_id"] for item in report["exceptions"]] == [posted["unknown payment"]]
        movements = {item["journal_id"]: item for item in report["movements"]}
        assert movements[posted["transfer"]]["transfer_minor"] == 10000
        assert movements[posted["transfer"]]["amount_minor"] == 0
        assert movements[posted["reversal"]]["reversal_of"] == posted["refund"]
        assert movements[posted["refund"]]["amount_minor"] == -movements[posted["reversal"]]["amount_minor"] == -5000
        assert posted["noncash invoice"] not in movements and posted["after cutoff"] not in movements
        for entry in [*report["opening_evidence"], *report["movements"], *report["exceptions"]]:
            persisted = api.get(entry["verification_path"], headers=reader).json()
            assert persisted["status"] == "verified"
            assert sum(line["debit"] - line["credit"] for line in persisted["journal"]["lines"]
                       if line["account"] in rules["cash_accounts"]) == entry["amount_minor"]
        assert api.get(report_path, headers=bearer(outside["credentials"]["reader"])).status_code == 404
        override = {**rules, "journal_activity": {posted["unknown payment"]: "operating"}}
        assert api.put(policy_path, headers=preparer, json={"expected_version": 1, "rules": override}).status_code == 201
        v2 = api.get(report_path, headers=reader).json()
        assert (v2["status"], v2["closing_cash_minor"], v2["activity_minor"]["operating"]) == ("reconciled", 146000, 36000)
        assert api.get(report_path + "&policy_version=1", headers=reader).json() == report
    engine.dispose()
