from fastapi.testclient import TestClient

from fintessera import organizations
from fintessera.api import create_app
from fintessera.db import database, migrate
from tests.test_access_preview import bearer, enroll, login
from tests.test_accounting import url
from tests.test_organizations import company, post_opening


def test_portfolio_task_counts_use_explicit_company_grants(url):
    engine, sessions = database(url)
    migrate(engine)
    with sessions.begin() as db:
        firm = organizations.create(db, "Synthetic accounting practice").id
        home = company(db, "Practice", firm)
        retail = company(db, "Retail client", firm)
        services = company(db, "Services client", firm)
        hidden = company(db, "Hidden client", firm)
        for tenant in (home, retail, services, hidden):
            enroll(db, tenant, "fixture-accountant", "accountant")
        for tenant in (retail, services):
            organizations.change_read_grant(db, home, "fixture-accountant", tenant, enable=True)
        journals = {tenant: post_opening(db, tenant, 200000) for tenant in (retail, hidden)}
    with TestClient(create_app(url)) as client:
        member = bearer(login(client, home, "fixture-accountant").json()["token"])
        for tenant, journal in journals.items():
            access = bearer(login(client, tenant, "fixture-accountant").json()["token"])
            source = client.post("/accounting-cases", headers=access, json={
                "category": "missing_document", "severity": "high", "title": "Request missing invoice",
                "period_start": "2026-07-01", "period_end": "2026-07-31",
                "sources": [{"kind": "journal", "reference": journal}], "notes": "Request receipt evidence.",
            })
            assert source.status_code == 201, source.text
        service_access = bearer(login(client, services, "fixture-accountant").json()["token"])
        path = "/workflows/month-end"
        workflow = client.put(path, headers=service_access, json={"expected_version": 0, "definition": {
            "title": "Service close", "nodes": [
                {"kind": "month_end_packet", "period_start": "2026-07-01", "period_end": "2026-07-31"},
                {"kind": "human_review"},
            ],
        }})
        assert workflow.status_code == 201, workflow.text
        execution = client.post(path + "/1/start", headers=service_access, content=b"")
        assert execution.status_code == 201, execution.text
        advance = client.post("/workflow-runs/" + execution.json()["id"] + "/advance",
                              headers=service_access, json={"checkpoint": 0})
        assert advance.status_code == 200, advance.text
        route = "/workspace/portfolio/tasks?as_of=2026-08-01"
        result = client.get(route, headers=member)
        assert result.status_code == 200, result.text
        rows = {row["id"]: row for row in result.json()["companies"]}
        assert set(rows) == {home, retail, services}
        assert (rows[retail]["open_cases"], rows[retail]["priority_cases"], rows[retail]["missing_documents"]) == (1, 1, 1)
        assert rows[retail]["close_reviews"] == 0 and rows[services]["close_reviews"] == 1
        assert rows[home]["priority_cases"] == rows[services]["priority_cases"] == 0
        older = client.get("/workspace/portfolio/tasks?as_of=2026-07-30", headers=member).json()
        assert not any(row["close_reviews"] for row in older["companies"])
        assert client.get(route, headers={**member, "X-FinTessera-Company": services}).status_code == 403
        with sessions.begin() as db:
            organizations.change_read_grant(db, home, "fixture-accountant", retail, enable=False)
        assert {row["id"] for row in client.get(route, headers=member).json()["companies"]} == {home, services}
    engine.dispose()

