from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timezone
from time import time

from fastapi.testclient import TestClient

from fintessera.api import create_app
from fintessera.db import database
from fintessera import accounting_calendar, scheduler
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


def test_dynamic_close_keeps_leap_month_and_independent_review_after_restart(url, monkeypatch):
    now = int(datetime(2028, 2, 29, 18, 29, tzinfo=timezone.utc).timestamp())
    monkeypatch.setattr(scheduler, "time", lambda: now)
    engine, sessions = database(url)
    with TestClient(create_app(url, demo=True)) as client:
        with sessions.begin() as db:
            accounting_calendar.configure_company(db, "riverstone", "Asia/Kolkata", None, None)
            relative = accounting_calendar.PeriodOptions(mode="previous_month")
            before = accounting_calendar.resolve(db, "riverstone", relative, now)
            assert before == {"period_start": "2028-01-01", "period_end": "2028-01-31", "timezone": "Asia/Kolkata"}
            next_year = int(datetime(2028, 12, 31, 19, 0, tzinfo=timezone.utc).timestamp())
            assert accounting_calendar.resolve(db, "riverstone", relative, next_year)["period_start"] == "2028-12-01"
            fiscal = accounting_calendar.PeriodOptions(mode="previous_fiscal_period")
            assert accounting_calendar.resolve(db, "riverstone", fiscal, now)["period_end"] == "2027-03-31"
            accounting_calendar.configure_company(db, "riverstone", "Asia/Kolkata", date(2028, 1, 15), date(2028, 2, 5))
            reporting = accounting_calendar.PeriodOptions(mode="reporting_period")
            assert accounting_calendar.resolve(db, "riverstone", reporting, now)["period_start"] == "2028-01-15"
        definition = {"title": "Dynamic close", "nodes": [
            {"kind": "month_end_packet", "period_start": "2026-07-01", "period_end": "2026-07-31"},
            {"kind": "human_review"}]}
        assert client.put("/workflows/dynamic-close", headers=PREP, json={
            "expected_version": 0, "definition": definition}).status_code == 201
        route = "/workflows/dynamic-close/1/schedule"
        options = {"every_seconds": 60, "period": {"mode": "previous_month"}}
        result = client.post(route, headers=PREP, json=options)
        assert result.status_code == 201, result.text
        schedule_id = result.json()["id"]
        assert client.post(route, headers=PREP, json=options).status_code == 409
    engine.dispose()
    restarted, sessions = database(url)
    now += 60
    scheduler.tick(sessions, now)
    with TestClient(create_app(url, demo=True)) as client:
        [run] = latest(client)
        assert (run["version"], run["status"]) == (1, "awaiting_review")
        packet_path = f"/workflow-runs/{run['id']}/close-package"
        packet = client.get(packet_path, headers=READ).json()
        assert packet["status"] == "awaiting_review"
        assert (packet["packet"]["period_start"], packet["packet"]["period_end"]) == ("2028-02-01", "2028-02-29")
        assert packet["packet"]["trial_balance"]["debits"] == packet["packet"]["trial_balance"]["credits"]
        checkpoint = f"/workflow-runs/{run['id']}/advance"
        assert client.post(checkpoint, headers=PREP, json={"checkpoint": 1}).status_code == 403
        assert client.post(checkpoint, headers=APPROVER, json={"checkpoint": 1}).json()["status"] == "completed"
        schedule = f"/workflow-schedules/{schedule_id}"
        assert not client.post(schedule + "/disable", headers=PREP).json()["enabled"]
        assert client.post(schedule + "/resume", headers=READ).status_code == 403
        assert client.post(schedule + "/resume", headers=PREP).json()["enabled"]
        scheduler.tick(sessions, now + 120)
        assert [row["id"] for row in latest(client)] == [run["id"]]
    restarted.dispose()
