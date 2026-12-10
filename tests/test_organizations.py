from argparse import Namespace
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from pathlib import Path

from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient

from fintessera import access, ledger, organizations
from fintessera.api import create_app
from fintessera.cli import provision
from fintessera.db import database, migrate
from fintessera.models import Workspace
from fintessera.schemas import Proposal
from tests.test_access_preview import bearer, enroll, login
from tests.test_accounting import url


def company(db, name, organization):
    return provision(db, Namespace(name=name, organization=organization, managed=True,
                                   start=date(2026, 1, 1), end=date(2026, 12, 31)))["workspace"]


def post_opening(db, tenant, amount):
    preparer = access.Principal(tenant, "fixture-preparer", "preparer", "", "fixture", "accountant")
    approver = access.Principal(tenant, "fixture-approver", "approver", "", "fixture", "approver")
    proposal = Proposal(booked=date(2026, 1, 1), memo="Synthetic opening",
                        lines=[{"account": "1000", "debit": amount},
                               {"account": "3000", "credit": amount}])
    run = ledger.prepare(db, preparer, "opening", proposal, {"kind": "fixture"})
    token, _ = ledger.approve(db, approver, run.id, run.digest)
    return ledger.execute(db, approver, run.id, token)["journal"]["id"]


def test_portfolio_company_scope_exports_and_revocation(url):
    engine, sessions = database(url)
    migrate(engine)
    with sessions.begin() as db:
        firm = organizations.create(db, "Synthetic firm").id
        outside = organizations.create(db, "Unrelated organization").id
        home = company(db, "Home company", firm)
        client_company = company(db, "Authorized client", firm)
        hidden = company(db, "Other client", firm)
        unrelated = company(db, "Outside company", outside)
        enroll(db, home, "accountant-user", "accountant")
        enroll(db, home, "admin-user", "administrator")
        client_journal = post_opening(db, client_company, 12200)
        unrelated_journal = post_opening(db, unrelated, 50100)
        organizations.change_read_grant(db, home, "accountant-user", client_company, enable=True)
        api_token = access.administer(db, home, "accountant-user", operation="api", days=1)["token"]

    selector = "X-FinTessera-Company"
    dates = "?start=2026-01-01&end=2026-12-31"
    with TestClient(create_app(url)) as client:
        token = login(client, home, "accountant-user").json()["token"]
        own = bearer(token)
        selected = {**own, selector: client_company}
        admin = bearer(login(client, home, "admin-user").json()["token"])
        assert client.get("/workspace/portfolio", headers=own).json() == {
            "organization": {"id": firm, "name": "Synthetic firm"}, "home": home,
            "companies": [{"id": home, "name": "Home company", "role": "preparer"},
                          {"id": client_company, "name": "Authorized client", "role": "reader"}],
        }
        assert client.get("/workspace", headers=selected).json()["role"] == "reader"
        assert client.get("/workspace", headers={**admin, selector: client_company}).status_code == 404
        assert client.get("/workspace", headers={**bearer(api_token), selector: client_company}).status_code == 403
        for inaccessible in (hidden, unrelated):
            assert client.get("/workspace", headers={**own, selector: inaccessible}).status_code == 404
        assert client.post("/auth/logout", headers=selected).status_code == 403
        assert client.get(f"/journals/{unrelated_journal}/verification", headers=selected).status_code == 404
        with ThreadPoolExecutor(2) as pool:
            home_report = pool.submit(client.get, "/overview", headers=own)
            company_report = pool.submit(client.get, "/overview", headers=selected)
            assert home_report.result().json()["cash"] == 0
            assert company_report.result().json()["cash"] == 12200
        csv = client.get("/reports/journals.csv" + dates, headers=selected).text
        assert client_journal in csv
        assert unrelated_journal not in csv

    with sessions.begin() as db:
        organizations.change_read_grant(db, home, "accountant-user", client_company, enable=False)
        actions = [event["action"] for event in organizations.history(db, firm)]
        assert actions.count("company_onboarded") == 3
        assert actions.count("company_read_granted") == actions.count("company_read_revoked") == 1
        assert [event["company"] for event in organizations.history(db, outside)] == [unrelated]
    with TestClient(create_app(url)) as client:
        assert client.get("/reports/journals.csv" + dates, headers=selected).status_code == 404
        assert client.get("/workspace", headers=own).json()["id"] == home
        with sessions.begin() as db:
            organizations.change_read_grant(db, home, "accountant-user", client_company, enable=True)
            access.administer(db, home, "accountant-user", operation="disable")
        assert client.get("/workspace", headers=selected).status_code == 401
    engine.dispose()


def test_organization_migration_preserves_existing_member_session(url):
    engine, sessions = database(url)
    config = Config()
    config.set_main_option("script_location", str(Path(organizations.__file__).parent / "migrations"))
    with engine.connect() as connection:
        config.attributes["connection"] = connection
        command.upgrade(config, "0011_bank_match_batches")
    with sessions.begin() as db:
        db.add(Workspace(id="existing-company", name="Existing company", currency="INR", synthetic=False))
        db.flush()
        enroll(db, "existing-company", "existing-member", "reviewer")
        member = db.get(access.Member, ("existing-company", "existing-member"))
        token = access.issue(db, member, "browser", 300, ledger.lock_workspace(db, member.tenant))["token"]
    with TestClient(create_app(url)) as client:
        identity = client.get("/workspace", headers=bearer(token)).json()
        assert identity["id"] == "existing-company"
        assert identity["member_role"] == "reviewer"
        data = client.get("/workspace/portfolio", headers=bearer(token)).json()
        assert data["organization"] == {"id": "existing-company", "name": "Existing company"}
        assert data["companies"] == [{"id": "existing-company", "name": "Existing company", "role": "reader"}]
    engine.dispose()


def test_delegated_administrator_manages_reads_without_financial_privileges(url):
    engine, sessions = database(url)
    migrate(engine)
    with sessions.begin() as db:
        firm = organizations.create(db, "Authorized firm").id
        unrelated = organizations.create(db, "Unrelated firm").id
        home = company(db, "Firm workspace", firm)
        target = company(db, "Firm client", firm)
        other = company(db, "Unrelated client", unrelated)
        enroll(db, home, "company-admin", "administrator")
        enroll(db, home, "firm-reader", "reviewer")
        organizations.delegate(db, home, "company-admin", enable=True)
    with TestClient(create_app(url)) as api:
        admin = bearer(login(api, home, "company-admin").json()["token"])
        reader = bearer(login(api, home, "firm-reader").json()["token"])
        path = "/workspace/organization/company-grants"
        grant = {"home": home, "company": target, "username": "firm-reader", "enabled": True}
        assert api.get("/workspace/portfolio", headers=admin).json()["can_manage"] is True
        directory = api.get("/workspace/organization", headers=admin).json()
        assert {row["id"] for row in directory["companies"]} == {home, target}
        assert api.post(path, headers=reader, json=grant).status_code == 403
        assert api.post(path, headers=admin, json={**grant, "company": other}).status_code == 404
        assert api.post(path, headers=admin, json={**grant, "username": "company-admin"}).status_code == 403
        assert api.post(path, headers=admin, json=grant).status_code == 200
        assert api.get("/workspace", headers={**reader, "X-FinTessera-Company": target}).json()["role"] == "reader"
        assert api.get("/workspace", headers={**admin, "X-FinTessera-Company": target}).status_code == 404
        sample = {"reference": "no-post", "proposal": {"booked": "2026-07-01", "memo": "Example",
                  "lines": [{"account": "1000", "debit": 100}, {"account": "3000", "credit": 100}]}}
        assert api.post("/runs", headers=admin, json=sample).status_code == 403
        with sessions.begin() as db:
            organizations.delegate(db, home, "company-admin", enable=False)
        assert api.get("/workspace/organization", headers=admin).status_code == 403
        assert api.post(path, headers=admin, json={**grant, "enabled": False}).status_code == 403
    engine.dispose()
