"""Run the OIDC code exchange against a disposable, loopback-only Keycloak realm."""

from argparse import Namespace
from datetime import date
from html.parser import HTMLParser
import json
from pathlib import Path
from secrets import token_urlsafe
import ssl
import subprocess
from tempfile import TemporaryDirectory
from time import sleep
from urllib.parse import parse_qs, urlsplit
from uuid import uuid4

from fastapi.testclient import TestClient
import httpx

from fintessera import access, oidc
from fintessera.api import create_app
from fintessera.cli import provision
from fintessera.db import database

IMAGE = "quay.io/keycloak/keycloak:26.8.2"
ORIGIN = "https://127.0.0.1:15443"
ISSUER = ORIGIN + "/realms/fintessera-fixture"
REDIRECT = "https://books.example.test/api/books/auth/oidc/callback"
CLIENT = "fintessera-fixture"


class SignInForm(HTMLParser):
    action = None

    def handle_starttag(self, tag, attributes):
        fields = dict(attributes)
        if tag == "form" and fields.get("id") == "kc-form-login":
            self.action = fields.get("action")


def metadata_from(provider):
    for _ in range(80):
        try:
            response = provider.get(ISSUER + "/.well-known/openid-configuration")
            if response.is_success:
                return response.json()
        except httpx.TransportError:
            pass
        sleep(1)
    raise RuntimeError("The disposable OIDC provider did not start")


def redeem(api, transport, username, password):
    result = api.post("/auth/oidc/start")
    assert result.status_code == 200
    attempt = result.json()
    form = SignInForm()
    form.parse(transport.get(attempt["authorization_url"]).text)
    assert form.action is not None and form.action.startswith(ISSUER + "/")
    login = transport.post(form.action, data={"username": username, "password": password})
    assert login.status_code in (302, 303), f"Provider authorization returned HTTP {login.status_code}"
    location = login.headers["location"]
    assert location.startswith(REDIRECT + "?")
    query = parse_qs(urlsplit(location).query)
    callback = {"state": query["state"][0], "code": query["code"][0], "browser_key": attempt["browser_key"],
                "issuer": query.get("iss", [None])[0]}
    return api.post("/auth/oidc/complete", json=callback)


def verify(scratch):
    fixture = scratch / "fixture"
    fixture.mkdir(mode=0o755)
    certificate, private_key = fixture / "server.crt", fixture / "server.key"
    subprocess.run(["openssl", "req", "-x509", "-newkey", "rsa:2048", "-sha256", "-nodes", "-days", "1",
                    "-keyout", str(private_key), "-out", str(certificate), "-subj", "/CN=localhost",
                    "-addext", "subjectAltName=IP:127.0.0.1"],
                   check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    # The private key is for this isolated container and one-day test certificate.
    private_key.chmod(0o644)
    client_secret, password = token_urlsafe(32), token_urlsafe(32)
    subjects = {user: str(uuid4()) for user in ("synthetic-reviewer", "synthetic-unlinked")}
    realm = {
        "realm": "fintessera-fixture", "enabled": True, "sslRequired": "all",
        "clients": [{"clientId": CLIENT, "secret": client_secret, "enabled": True, "protocol": "openid-connect",
                     "publicClient": False, "clientAuthenticatorType": "client-secret", "standardFlowEnabled": True,
                     "directAccessGrantsEnabled": False, "redirectUris": [REDIRECT],
                     "attributes": {"pkce.code.challenge.method": "S256", "id.token.signed.response.alg": "RS256"}}],
        "users": [{"id": subject, "username": name, "enabled": True, "firstName": "Synthetic", "lastName": "Fixture",
                   "email": name + "@example.test", "emailVerified": True,
                   "credentials": [{"type": "password", "value": password, "temporary": False}]}
                  for name, subject in subjects.items()],
    }
    (fixture / "fintessera-fixture-realm.json").write_text(json.dumps(realm), encoding="utf-8")
    container = "fintessera-oidc-" + uuid4().hex[:10]
    subprocess.run(["docker", "run", "--detach", "--rm", "--name", container,
                    "--publish", "127.0.0.1:15443:8443",
                    "--volume", f"{fixture}:/opt/keycloak/data/import:ro", IMAGE,
                    "start-dev", "--import-realm", "--hostname", ORIGIN, "--http-enabled=false",
                    "--https-certificate-file", "/opt/keycloak/data/import/server.crt",
                    "--https-certificate-key-file", "/opt/keycloak/data/import/server.key"],
                   check=True, stdout=subprocess.DEVNULL)
    try:
        context = ssl.create_default_context(cafile=str(certificate))
        with httpx.Client(verify=context, trust_env=False, timeout=3, follow_redirects=False) as transport:
            metadata = metadata_from(transport)
        assert metadata["issuer"] == ISSUER and "S256" in metadata["code_challenge_methods_supported"]
        provider = oidc.Provider(ISSUER, metadata["authorization_endpoint"], metadata["token_endpoint"],
                                 metadata["jwks_uri"], REDIRECT, CLIENT, client_secret)
        provider.client = lambda: httpx.Client(verify=context, trust_env=False, timeout=5, follow_redirects=False)
        url = f"sqlite:///{scratch / 'synthetic.db'}"
        engine, sessions = database(url)
        with TestClient(create_app(url, oidc_provider=provider, legacy_credentials=False)) as api:
            with sessions.begin() as db:
                company = provision(db, Namespace(name="Interoperability company", managed=True,
                                    start=date(2026, 1, 1), end=date(2026, 12, 31)))["workspace"]
                member = access.AccountInput(username="synthetic-reviewer", password=token_urlsafe(32))
                access.administer(db, company, member.username, role="reviewer", operation="enroll", account=member)
                oidc.manage(db, provider, company, member.username, subjects[member.username], revoke=False)
            with provider.client() as linked_transport:
                linked = redeem(api, linked_transport, "synthetic-reviewer", password)
            assert linked.status_code == 200, f"OIDC exchange returned HTTP {linked.status_code}"
            headers = {"Authorization": "Bearer " + linked.json()["token"]}
            observed = api.get("/workspace", headers=headers).json()
            assert observed["id"] == company and observed["role"] == "reader"
            with provider.client() as unlinked_transport:
                unlinked = redeem(api, unlinked_transport, "synthetic-unlinked", password)
            assert unlinked.status_code == 403
            with sessions.begin() as db:
                oidc.manage(db, provider, company, member.username, subjects[member.username], revoke=True)
            assert api.get("/workspace", headers=headers).status_code == 401
        engine.dispose()
        print(json.dumps({"provider": IMAGE, "tls": "verified", "authorization_code_pkce": "passed",
                          "bound_company_reader": "passed", "unlinked_account_denied": "passed",
                          "local_session_revocation": "passed"}))
    finally:
        subprocess.run(["docker", "stop", "--time", "5", container], stdout=subprocess.DEVNULL, check=True)


if __name__ == "__main__":
    with TemporaryDirectory(prefix="fintessera-keycloak-") as location:
        verify(Path(location))
