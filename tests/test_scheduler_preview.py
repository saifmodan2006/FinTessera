from concurrent.futures import ThreadPoolExecutor
from time import time

from fastapi.testclient import TestClient

from fintessera.api import create_app
from fintessera.db import database
from fintessera import scheduler
from tests.test_accounting import APPROVER, OTHER, PREP, READ, url


FLOW = {"title": "Scheduled review", "nodes": [
    {"kind": "trial_balance"}, {"kind": "branch", "balanced_next": 4, "unbalanced_next": 3},
    {"kind": "bank_review"}, {"kind": "human_review"}, {"kind": "invoice_review"}]}


def latest(client):
    return client.get("/workflow-runs", headers=READ).json()


def test_scheduled_branch_recovers_and_stops_for_human(url, monkeypatch):
    now = int(time())
    monkeypatch.setattr(scheduler, "time", lambda: now)
    _, sessions = database(url)
    definition = {"expected_version": 0, "definition": FLOW}
    with TestClient(create_app(url, demo=True)) as client:
        wrong = {**FLOW, "nodes": [FLOW["nodes"][0], {"kind": "branch", "balanced_next": 1, "unbalanced_next": 3}]}
        assert client.put("/workflows/invalid-branch", headers=PREP,
                          json={"expected_version": 0, "definition": wrong}).status_code == 422
        assert client.put("/workflows/scheduled-review", headers=PREP, json=definition).status_code == 201
        route = "/workflows/scheduled-review/1/schedule"
        assert client.post(route, headers=READ, json={"every_seconds": 60}).status_code == 403
        response = client.post(route, headers=PREP, json={"every_seconds": 60})
        assert response.status_code == 201, response.text
        schedule = response.json()
        assert client.get("/workflow-schedules", headers=OTHER).json() == []
        assert latest(client) == []
    # Concurrent schedulers after downtime admit only one run. Each stage commits durably.
    with ThreadPoolExecutor(2) as pool:
        list(pool.map(lambda _: scheduler.tick(sessions, now + 120), range(2)))
    scheduler.tick(sessions, now + 120)
    with TestClient(create_app(url, demo=True)) as client:
        [run] = latest(client)
        assert run["status"] == "awaiting_review"
        assert [node["kind"] for node in run["results"]] == ["trial_balance", "branch"]
        assert run["results"][1]["result"]["next_step"] == 4
        path = f"/workflow-runs/{run['id']}/advance"
        assert client.post(path, headers=PREP, json={"checkpoint": 3}).status_code == 403
        assert client.post(path, headers=APPROVER, json={"checkpoint": 3}).status_code == 200
        scheduler.tick(sessions, now + 121)
        assert latest(client)[0]["status"] == "completed"
        assert client.post(f"/workflow-schedules/{schedule['id']}/disable", headers=PREP, content=b"").status_code == 200
        scheduler.tick(sessions, now + 190)
        assert len(latest(client)) == 1


def test_branch_results_stop_at_end_after_negative_check(url, monkeypatch):
    monkeypatch.setattr("fintessera.agents.review_trial_balance", lambda db, tenant: {"balanced": False})
    with TestClient(create_app(url, demo=True)) as client:
        definition = {"title": "Negative case", "nodes": [
            {"kind": "trial_balance"}, {"kind": "branch", "balanced_next": 3, "unbalanced_next": 4},
            {"kind": "human_review"}]}
        assert client.put("/workflows/negative", headers=PREP,
                          json={"expected_version": 0, "definition": definition}).status_code == 201
        execution = client.post("/workflows/negative/1/start", headers=PREP, content=b"").json()
        path = f"/workflow-runs/{execution['id']}/advance"
        assert client.post(path, headers=PREP, json={"checkpoint": 0}).status_code == 200
        state = client.post(path, headers=PREP, json={"checkpoint": 1}).json()
        assert state["status"] == "completed"
        assert state["results"][1]["result"] == {"balanced": False, "next_step": 4}
