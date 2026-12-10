from argparse import Namespace
from concurrent.futures import ThreadPoolExecutor
from datetime import date

from fastapi.testclient import TestClient

from fintessera import invitations
from fintessera.api import create_app
from fintessera.cli import provision
from fintessera.db import database
from tests.test_access_preview import PASSWORD, bearer, login
from tests.test_accounting import url


def test_company_invitation_is_revocable_expiring_and_single_use(url, monkeypatch):
    engine, sessions = database(url)
    now = 3000
    monkeypatch.setattr(invitations, "time", lambda: now)
    with TestClient(create_app(url, legacy_credentials=False)) as api:
        with sessions.begin() as db:
            company = provision(db, Namespace(name="Invitation fixture", managed=True,
                                start=date(2026, 1, 1), end=date(2026, 12, 31)))["workspace"]
            revoked = invitations.manage(db, company, "revoked-user", role="accountant")["invitation"]
            invitations.manage(db, company, "revoked-user", role="accountant", revoke=True)
            expired = invitations.manage(db, company, "expired-user", role="reviewer")["invitation"]
        now += 86400
        with sessions.begin() as db:
            live = invitations.manage(db, company, "new-reviewer", role="reviewer")["invitation"]

        def redeem(token):
            return api.post("/auth/accept-invitation", json={"invitation": token, "password": PASSWORD})

        for token in (revoked, expired):
            assert redeem(token).status_code == 401
        with ThreadPoolExecutor(2) as pool:
            first = pool.submit(redeem, live)
            second = pool.submit(redeem, live)
            assert sorted([first.result().status_code, second.result().status_code]) == [200, 401]
        assert redeem(live).status_code == 401
        with sessions.begin() as db:
            assert db.get(invitations.Invitation, (company, "new-reviewer")).token_hash != live
        token = login(api, company, "new-reviewer").json()["token"]
        workspace = api.get("/workspace", headers=bearer(token)).json()
        assert (workspace["id"], workspace["member_role"], workspace["role"]) == (company, "reviewer", "reader")
    engine.dispose()
