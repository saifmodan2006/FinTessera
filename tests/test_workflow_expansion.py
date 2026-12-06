from fastapi.testclient import TestClient

from fintessera.api import create_app
from tests.test_accounting import PREP, APPROVER, OTHER, READ, client, url


NODES = [{"kind": "trial_balance"}, {"kind": "human_review"}, {"kind": "bank_review"}]


def save(client, nodes=NODES, version=0):
    return client.put("/workflows/close", headers=PREP,
                      json={"expected_version": version, "definition": {"title": "Close review", "nodes": nodes}})


def advance(client, run, checkpoint, headers=PREP):
    return client.post(f"/workflow-runs/{run}/advance", headers=headers, json={"checkpoint": checkpoint})


def test_stale_save_invalid_node_and_pause_recovery(url):
    with TestClient(create_app(url, demo=True)) as client:
        assert save(client, [{"kind": "execute_external_payment"}]).status_code == 422
        assert save(client).status_code == 201
        assert save(client).status_code == 409
        result = client.post("/workflows/close/1/start", headers=PREP, content=b"")
        assert result.status_code == 201, result.text
        run = result.json()["id"]
        assert advance(client, run, 0).json()["status"] == "awaiting_review"
        assert advance(client, run, 0).status_code == 409
        assert advance(client, run, 1).status_code == 403
        assert save(client, [{"kind": "trial_balance"}], 1).status_code == 201
    with TestClient(create_app(url, demo=True)) as client:
        assert advance(client, run, 1, OTHER).status_code == 404
        assert advance(client, run, 1, APPROVER).json()["status"] == "ready"
        current = advance(client, run, 2).json()
        assert current["status"] == "completed"
        assert current["version"] == 1
        assert [item["kind"] for item in current["results"]] == [node["kind"] for node in NODES]
        assert client.get("/workflow-runs", headers=OTHER).json() == []
        assert client.get("/workflow-runs", headers=READ).json()[0]["checkpoint"] == 3


def test_workflow_cancellation_is_terminal(client):
    assert save(client).status_code == 201
    run = client.post("/workflows/close/1/start", headers=PREP, content=b"").json()["id"]
    route = f"/workflow-runs/{run}/cancel"
    assert client.post(route, headers=READ, content=b"").status_code == 403
    assert client.post(route, headers=PREP, content=b"").json()["status"] == "cancelled"
    assert advance(client, run, 0).status_code == 409


def test_accounting_check_is_catalogued_and_preserves_review_gate(client):
    before = client.get("/reports", headers=READ).json()
    assert save(client, [{"kind": "accounting_check", "agent": "post-journal"}]).status_code == 422
    assert save(client, [{"kind": "accounting_check", "agent": "source-integrity"}, {"kind": "human_review"}]).status_code == 201
    run = client.post("/workflows/close/1/start", headers=PREP, content=b"").json()["id"]
    paused = advance(client, run, 0).json()
    assert paused["status"] == "awaiting_review"
    assert paused["results"][0]["result"]["result"]["verified"] == 4
    assert advance(client, run, 1).status_code == 403
    assert advance(client, run, 1, APPROVER).json()["status"] == "completed"
    assert client.get("/reports", headers=READ).json() == before


def test_workflow_portability_verifies_digest_and_keeps_controls(client):
    assert save(client).status_code == 201
    route = "/workflows/close/1/export"
    assert client.get(route, headers=OTHER).status_code == 404
    bundle = client.get(route, headers=READ).json()
    assert set(bundle) == {"format", "definition", "sha256"}
    data = {"expected_version": 0, "bundle": bundle}
    assert client.post("/workflows/cloned/import", headers=READ, json=data).status_code == 403
    damaged = {**data, "bundle": {**bundle, "sha256": "0" * 64}}
    assert client.post("/workflows/cloned/import", headers=PREP, json=damaged).status_code == 409
    assert client.post("/workflows/cloned/import", headers=PREP, json=data).status_code == 201
    assert client.post("/workflows/cloned/import", headers=PREP, json=data).status_code == 409
    assert client.get("/workflows/cloned/1/export", headers=READ).json() == bundle
    run = client.post("/workflows/cloned/1/start", headers=PREP, content=b"").json()["id"]
    assert advance(client, run, 0).json()["status"] == "awaiting_review"
    assert advance(client, run, 1, PREP).status_code == 403
