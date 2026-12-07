from datetime import date

from fintessera.db import database
from fintessera.models import Period
from tests.test_accounting import OTHER, READ, approve, client, execute, upload, url


def test_recovery_reads_authorized_and_persisted_posting_state(client, monkeypatch):
    run = upload(client).json()
    path = f"/runs/{run['id']}/recovery"
    assert client.get(path, headers=OTHER).status_code == 404
    assert client.get(path, headers=READ).json()["status"] == "awaiting_approval"
    approved = approve(client, run).json()
    assert client.get(path, headers=READ).json()["status"] == "approval_recorded"
    before = client.get("/evidence", headers=READ).json()
    with monkeypatch.context() as patch:
        patch.setattr("fintessera.posting_recovery.time", lambda: approved["expires"] + 1)
        assert client.get(path, headers=READ).json()["action"] == "obtain_new_approval"
    assert client.get("/evidence", headers=READ).json() == before
    posted = execute(client, run, approved["token"]).json()["journal"]
    state = client.get(path, headers=READ).json()
    assert (state["status"], state["action"], state["journal_id"]) == ("posted_verified", "retain_readback", posted["id"])
    assert execute(client, run, approved["token"]).status_code == 409


def test_recovery_detects_a_closed_period_before_posting(client, url):
    run = upload(client).json()
    _, sessions = database(url)
    with sessions.begin() as db:
        db.get(Period, ("riverstone", date(2026, 4, 1))).locked = True
    response = client.get(f"/runs/{run['id']}/recovery", headers=READ).json()
    assert response["status"] == "blocked" and response["action"] == "review_current_inputs"
    assert response["journal_id"] is None and "open period" in response["reason"]
