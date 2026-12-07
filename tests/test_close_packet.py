from time import time

from fastapi.testclient import TestClient

from fintessera import scheduler
from fintessera.api import create_app
from fintessera.db import database
from tests.test_accounting import APPROVER, OTHER, PREP, READ, url
from tests.test_subledger import settle


def draft_income(client, reference, booked):
    draft = client.post("/runs", headers=PREP, json={"reference": reference, "proposal": {
        "booked": booked, "memo": reference, "lines": [
            {"account": "1000", "debit": 2500}, {"account": "4000", "credit": 2500},
        ],
    }})
    assert draft.status_code == 201, draft.text
    settle(client, draft.json())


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
