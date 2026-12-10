from time import time

from fastapi.testclient import TestClient

from fintessera import scheduler
from fintessera.api import create_app
from fintessera.db import database
from tests.test_accounting import APPROVER, OTHER, PREP, READ, approve, client, execute, url
from tests.test_procurement import purchase_example
from tests.test_subledger import settle


def draft_income(client, reference, booked):
    draft = client.post("/runs", headers=PREP, json={"reference": reference, "proposal": {
        "booked": booked, "memo": reference, "lines": [
            {"account": "1000", "debit": 2500}, {"account": "4000", "credit": 2500},
        ],
    }})
    assert draft.status_code == 201, draft.text
    settle(client, draft.json())


def test_close_evidence_is_executed_and_review_becomes_stale(client):
    cutoff = "2026-07-31"
    supplier = "Close Fixture Supplier"
    invoice = {"direction": "purchase", "party": supplier, "number": "EXPECTED-01", "booked": "2026-07-27"}
    purchase = purchase_example()
    purchase["invoices"][0].update(unit_minor=130, net_minor=1300)
    node = {
        "kind": "month_end_packet", "period_start": "2026-07-01", "period_end": cutoff,
        "evidence": {
            "expected_invoices": [invoice],
            "statements": [
                {"direction": "purchase", "party": supplier, "as_of": cutoff, "currency": "INR",
                 "lines": [{"invoice": "EXPECTED-01", "outstanding_minor": 1250}]},
                {"direction": "sale", "party": "Close Fixture Customer", "as_of": cutoff, "currency": "INR", "lines": []},
            ],
            "purchases": [purchase],
            "adjustments": [{"reference": "ACCRUE-01", "explanation": "Accrue supported services",
                             "proposal": {"booked": cutoff, "memo": "July accrual", "lines": [
                                 {"account": "5000", "debit": 1300}, {"account": "2000", "credit": 1300}]}}],
        },
    }
    path = "/workflows/close-evidence"
    definition = {"title": "Close with evidence", "nodes": [node, {"kind": "human_review"}]}
    payload = {"expected_version": 0, "definition": definition}
    response = client.put(path, headers=PREP, json=payload)
    assert response.status_code == 201, response.text
    run = client.post(path + "/1/start", headers=PREP, content=b"").json()
    execution = f"/workflow-runs/{run['id']}"
    before = client.get("/reports", headers=READ).json()
    step = client.post(execution + "/advance", headers=PREP, json={"checkpoint": 0})
    assert step.status_code == 200, step.text
    package = client.get(execution + "/close-package", headers=READ).json()["packet"]
    assert package["format"] == "fintessera.close-preparation/v2"
    assert package["exceptions"]["missing_expected_invoices"] == 1
    assert package["exceptions"]["purchase_discrepancies"] == 1
    assert package["exceptions"]["statement_discrepancies"] == 1
    checks = package["supporting_checks"]
    assert checks["expected_invoices"][0]["journal_id"] is None
    assert checks["statements"][0]["difference_minor"] == 1250
    assert checks["adjustments"][0]["simulation"]["profit_change"] == -1300
    adjustment = execution + "/close-adjustment?reference=ACCRUE-01"
    assert client.post(adjustment, headers=READ, content=b"").status_code == 403
    drafted = client.post(adjustment, headers=PREP, content=b"")
    assert drafted.status_code == 201, drafted.text
    prepared = drafted.json()
    assert prepared["status"] == "pending"
    assert prepared["evidence"]["close_snapshot_sha256"] == package["snapshot_sha256"]
    assert client.post(adjustment, headers=PREP, content=b"").status_code == 409
    token = approve(client, prepared).json()["token"]
    assert client.get("/reports", headers=READ).json() == before
    draft = client.post("/documents/invoice", headers=PREP, json={**invoice, "total": "12.50", "currency": "INR"})
    assert draft.status_code == 201, draft.text
    settle(client, draft.json())
    assert client.get(execution + "/close-package", headers=READ).json()["status"] == "outdated"
    assert client.post(execution + "/advance", headers=APPROVER, json={"checkpoint": 1}).status_code == 409
    assert client.post(adjustment, headers=PREP, content=b"").status_code == 409
    assert execute(client, prepared, token).status_code == 409
    node["evidence"]["statements"][0]["as_of"] = "2026-07-30"
    assert client.put(path, headers=PREP, json={**payload, "expected_version": 1}).status_code == 422


def test_scheduled_dated_close_survives_restart_and_invalidates_stale_review(url, monkeypatch):
    now = int(time())
    monkeypatch.setattr(scheduler, "time", lambda: now)
    definition = {"title": "July preparation", "nodes": [
        {"kind": "month_end_packet", "period_start": "2026-07-01", "period_end": "2026-07-31"},
        {"kind": "human_review"},
    ]}
    with TestClient(create_app(url, demo=True)) as client:
        invalid = [definition["nodes"][0]]
        assert client.put("/workflows/close-review", headers=PREP, json={"expected_version": 0,
                          "definition": {**definition, "nodes": invalid}}).status_code == 422
        saved = client.put("/workflows/close-review", headers=PREP,
                           json={"expected_version": 0, "definition": definition})
        assert saved.status_code == 201, saved.text
        schedule = client.post("/workflows/close-review/1/schedule", headers=PREP, json={"every_seconds": 60})
        assert schedule.status_code == 201, schedule.text
    _, sessions = database(url)
    scheduler.tick(sessions, now + 60)
    with TestClient(create_app(url, demo=True)) as client:
        [run] = client.get("/workflow-runs", headers=READ).json()
        path = f"/workflow-runs/{run['id']}"
        assert client.get(path + "/close-package", headers=OTHER).status_code == 404
        response = client.get(path + "/close-package", headers=READ)
        assert response.status_code == 200, response.text
        exported = response.json()
        assert exported["status"] == "awaiting_review"
        packet = exported["packet"]
        assert packet["journals"]["unverified_count"] == 0
        assert packet["period_profit_and_loss"] == {"revenue": 1850000, "expense": 645000, "profit": 1205000}
        assert packet["trial_balance"]["debits"] == packet["trial_balance"]["credits"]
        assert packet["exceptions"]["unmatched_bank_rows"] == 3
        assert client.post(path + "/advance", headers=PREP, json={"checkpoint": 1}).status_code == 403
        draft_income(client, "Future income", "2026-08-01")
        assert client.get(path + "/close-package", headers=READ).json()["status"] == "awaiting_review"
        draft_income(client, "July income", "2026-07-31")
        stale = client.get(path + "/close-package", headers=READ).json()
        assert stale["status"] == "outdated" and stale["packet"] == packet
        assert client.post(path + "/advance", headers=APPROVER, json={"checkpoint": 1}).status_code == 409
        new = client.post("/workflows/close-review/1/start", headers=PREP, content=b"").json()
        fresh = f"/workflow-runs/{new['id']}"
        assert client.post(fresh + "/advance", headers=PREP, json={"checkpoint": 0}).status_code == 200
        assert client.post(fresh + "/advance", headers=APPROVER, json={"checkpoint": 1}).status_code == 200
        exported = client.get(fresh + "/close-package", headers=READ).json()
        assert exported["status"] == "completed"
        assert exported["review"]["snapshot_sha256"] == exported["packet"]["snapshot_sha256"]
        assert exported["packet"]["period_profit_and_loss"]["profit"] == 1207500
