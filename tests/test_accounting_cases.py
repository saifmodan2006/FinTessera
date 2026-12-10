from tests.test_accounting import APPROVER, OTHER, PREP, READ, client, url


def test_case_assignment_resolution_and_reopening_preserve_ledger(client):
    path = "/accounting-cases"
    before = client.get("/reports", headers=READ).json()
    source = {"kind": "bank", "reference": "bank-018"}
    data = {"category": "bank", "severity": "high", "title": "Unidentified July payment",
            "period_start": "2026-07-01", "period_end": "2026-07-31", "impact_minor": -210000,
            "sources": [source], "notes": "Fixture bank evidence needs review"}
    assert client.post(path, headers=READ, json=data).status_code == 403
    assert client.post(path, headers=PREP, json={**data, "sources": [{"kind": "bank", "reference": "unknown"}]}).status_code == 404
    response = client.post(path, headers=PREP, json=data)
    assert response.status_code == 201, response.text
    case = response.json()
    item = path + "/" + case["id"]
    assert client.post(path, headers=PREP, json=data).status_code == 409
    assert client.get(path + "?severity=high&q=july", headers=READ).json()[0]["id"] == case["id"]
    assert client.get(item, headers=OTHER).status_code == 404
    assignment = {"cases": [{"id": case["id"], "version": 1}], "assignee": "demo-preparer",
                  "reviewer": "demo-approver", "due": "2026-08-10"}
    assert client.post(path + "/assign", headers=PREP, json={**assignment, "reviewer": "demo-preparer"}).status_code == 422
    assigned = client.post(path + "/assign", headers=PREP, json=assignment).json()[0]
    assert (assigned["state"], assigned["version"]) == ("assigned", 2)
    assert client.post(path + "/assign", headers=PREP, json=assignment).status_code == 409
    review = client.post(item + "/submit", headers=PREP, json={"version": 2, "notes": "Source checked"}).json()
    assert (review["state"], review["submitted_notes"]) == ("awaiting_review", "Source checked")
    decision = {"version": 3, "notes": "Review complete and recorded"}
    assert client.post(item + "/resolve", headers=PREP, json=decision).status_code == 403
    assert client.post(item + "/resolve", headers=APPROVER, json=decision).json()["state"] == "resolved"
    assert client.get(item, headers=READ).json()["resolution_notes"] == decision["notes"]
    assert client.post(item + "/reopen", headers=PREP, json={"version": 4, "notes": "New information"}).json()["state"] == "assigned"
    history = client.get(item, headers=READ).json()["history"]
    assert [row["action"] for row in history] == ["accounting_case_reopened", "accounting_case_resolved",
        "accounting_case_submitted", "accounting_case_assigned", "accounting_case_created"]
    assert history[1]["notes"] == decision["notes"]
    assert client.get("/reports", headers=READ).json() == before


def test_close_can_capture_case_without_duplicating_evidence(client):
    path = "/workflows/case-close"
    definition = {"title": "Close case test", "nodes": [
        {"kind": "month_end_packet", "period_start": "2026-07-01", "period_end": "2026-07-31"},
        {"kind": "human_review"},
    ]}
    assert client.put(path, headers=PREP, json={"expected_version": 0, "definition": definition}).status_code == 201
    run = client.post(path + "/1/start", headers=PREP, content=b"").json()
    execution = "/workflow-runs/" + run["id"]
    assert client.post(execution + "/advance", headers=PREP, json={"checkpoint": 0}).status_code == 200
    route = execution + "/accounting-cases"
    first = client.post(route, headers=PREP, content=b"")
    assert first.status_code == 200, first.text
    assert any(row["category"] == "bank" for row in first.json())
    assert client.post(route, headers=PREP, content=b"").json() == first.json()
