from argparse import Namespace
from datetime import date

from fastapi.testclient import TestClient

from fintessera import access
from fintessera.api import create_app
from fintessera.cli import provision
from fintessera.db import database, migrate
from tests.test_accounting import PREP, READ, url

PASSWORD = "synthetic-only-local-passphrase"
RESET = "different-synthetic-passphrase"


def enroll(db, tenant, username, role):
    return access.administer(db, tenant, username, operation="enroll", role=role,
                             account=access.AccountInput(username=username, password=PASSWORD))


def login(client, tenant, user, password=PASSWORD):
    return client.post("/auth/login", json={"workspace": tenant, "username": user, "password": password})


def bearer(token):
    return {"Authorization": "Bearer " + token}


def test_member_sessions_are_tenant_scoped_revocable_and_restart_safe(url):
    engine, sessions = database(url)
    migrate(engine)
    with sessions.begin() as db:
        args = Namespace(name="Synthetic private test", start=date(2026, 4, 1), end=date(2027, 3, 31), managed=True)
        tenant = provision(db, args)["workspace"]
        enroll(db, tenant, "audit-user", "reviewer")
        enroll(db, tenant, "posting-user", "accountant")
    with TestClient(create_app(url, demo=True, legacy_credentials=False)) as client:
        assert client.get("/workspace", headers=READ).status_code == 200
        assert login(client, "riverstone", "audit-user").status_code == 401
        assert login(client, tenant, "audit-user", RESET).status_code == 401
        browser = login(client, tenant, "audit-user").json()["token"]
        identity = client.get("/workspace", headers=bearer(browser)).json()
        assert (identity["id"], identity["role"], identity["member_role"]) == (tenant, "reader", "reviewer")
        assert client.get("/journals", headers=bearer(browser)).json() == []
        assert client.post("/runs", headers=bearer(browser), json={"reference": "F-02",
            "proposal": {"booked": "2026-07-08", "memo": "Example", "lines": [
                {"account": "1000", "debit": 1}, {"account": "3000", "credit": 1}]}}).status_code == 403
    with TestClient(create_app(url, demo=False, legacy_credentials=False)) as client:
        assert client.get("/workspace", headers=PREP).status_code == 401
        assert client.get("/workspace", headers=bearer(browser)).status_code == 200
        assert client.post("/auth/logout", headers=bearer(browser), content=b"").status_code == 200
        assert client.get("/workspace", headers=bearer(browser)).status_code == 401
        old = login(client, tenant, "posting-user").json()["token"]
        with sessions.begin() as db:
            issued = access.administer(db, tenant, "posting-user", operation="api", days=1)
        api_token = issued["token"]
        assert client.get("/workspace", headers=bearer(api_token)).json()["role"] == "reader"
        with sessions.begin() as db:
            access.administer(db, tenant, "posting-user", operation="reset",
                              account=access.AccountInput(username="posting-user", password=RESET))
        assert client.get("/workspace", headers=bearer(old)).status_code == 401
        assert client.get("/workspace", headers=bearer(api_token)).status_code == 401
        assert login(client, tenant, "posting-user").status_code == 401
        assert login(client, tenant, "posting-user", RESET).status_code == 200


def test_session_expiration_and_throttling(url, monkeypatch):
    engine, sessions = database(url)
    migrate(engine)
    with sessions.begin() as db:
        tenant = provision(db, Namespace(name="Synthetic expiring test", start=date(2026, 4, 1),
                           end=date(2027, 3, 31), managed=True))["workspace"]
        enroll(db, tenant, "audit-user", "reviewer")
    current = 1000
    monkeypatch.setattr(access, "time", lambda: current)
    monkeypatch.setattr(access.LoginThrottle, "take",
                        access.LoginThrottle.take)
    with TestClient(create_app(url)) as client:
        token = login(client, tenant, "audit-user").json()["token"]
        current += access.SESSION_LIFETIME
        assert client.get("/workspace", headers=bearer(token)).status_code == 401
    throttle = access.LoginThrottle()
    for _ in range(throttle.limit):
        throttle.take("synthetic-peer", tenant, "audit-user")
    import pytest
    from fintessera.ledger import LedgerError
    with pytest.raises(LedgerError) as raised:
        throttle.take("synthetic-peer", tenant, "audit-user")
    assert raised.value.status == 429
