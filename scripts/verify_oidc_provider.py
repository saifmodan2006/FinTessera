"""Run the OIDC code exchange against a disposable, loopback-only Keycloak realm."""

from argparse import Namespace
import asyncio
from datetime import date
from hashlib import sha256
from html.parser import HTMLParser
import json
import os
from pathlib import Path
from secrets import token_urlsafe
import ssl
import subprocess
from tempfile import TemporaryDirectory
from threading import Thread
from time import sleep
from urllib.parse import parse_qs, quote_plus, urlsplit
from uuid import uuid4

from fastapi.testclient import TestClient
import httpx
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client
import uvicorn

from fintessera import access, oidc
from fintessera.api import create_app
from fintessera.cli import provision
from fintessera.db import database
from fintessera.remote_mcp import METADATA_PATH, OAuthResource, READ_SCOPE, remote_app

IMAGE = "quay.io/keycloak/keycloak:26.8.2"
ORIGIN = "https://127.0.0.1:15443"
ISSUER = ORIGIN + "/realms/fintessera-fixture"
REDIRECT = "https://books.example.test/api/books/auth/oidc/callback"
CLIENT = "fintessera-fixture"
MCP_ORIGIN = "https://127.0.0.1:15444"
MCP_RESOURCE = MCP_ORIGIN + "/mcp"
MCP_CLIENT = "mcp-client-fixture"
MCP_INTROSPECTION = MCP_RESOURCE
INSPECTOR = "@modelcontextprotocol/inspector@2.18.0"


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


def authorize(transport, authorization_url, username, password):
    form = SignInForm()
    form.feed(transport.get(authorization_url).text)
    assert form.action is not None and form.action.startswith(ISSUER + "/")
    login = transport.post(form.action, data={"username": username, "password": password})
    assert login.status_code in (302, 303), f"Provider authorization returned HTTP {login.status_code}"
    location = login.headers["location"]
    assert location.startswith(REDIRECT + "?")
    return parse_qs(urlsplit(location).query)


def redeem(api, transport, username, password):
    result = api.post("/auth/oidc/start")
    assert result.status_code == 200
    attempt = result.json()
    query = authorize(transport, attempt["authorization_url"], username, password)
    callback = {"state": query["state"][0], "code": query["code"][0], "browser_key": attempt["browser_key"],
                "issuer": query.get("iss", [None])[0]}
    return api.post("/auth/oidc/complete", json=callback)


def mcp_token(provider, metadata, user, password, secret):
    state, verifier = token_urlsafe(32), token_urlsafe(32)
    with provider.client() as transport:
        url = httpx.URL(metadata["authorization_endpoint"], params={
            "response_type": "code", "client_id": MCP_CLIENT, "redirect_uri": REDIRECT, "state": state,
            "scope": "openid " + READ_SCOPE, "code_challenge_method": "S256",
            "code_challenge": oidc.encode(sha256(verifier.encode()).digest()),
        })
        code = authorize(transport, url, user, password)
        assert code["state"] == [state]
        issued = transport.post(metadata["token_endpoint"], auth=(MCP_CLIENT, secret), data={
            "grant_type": "authorization_code", "code": code["code"][0], "redirect_uri": REDIRECT,
            "code_verifier": verifier,
        })
        assert issued.status_code == 200
        return issued.json()["access_token"]


def inspect_cli(certificate, token, company):
    with TemporaryDirectory(prefix="fintessera-inspector-") as scratch:
        config = Path(scratch) / "mcp.json"
        config.write_text(json.dumps({"mcpServers": {"fixture": {
            "type": "http", "url": MCP_RESOURCE, "protocolEra": "legacy",
            "headers": {"Authorization": "Bearer " + token},
        }}}), encoding="utf-8")
        config.chmod(0o600)
        result = subprocess.run(["npx", "--yes", INSPECTOR, "--cli", "--config", str(config), "--server", "fixture",
                                 "--method", "tools/call", "--tool-name", "list_companies", "--format", "json"],
                                env={**os.environ, "NODE_EXTRA_CA_CERTS": str(certificate),
                                     "MCP_INSPECTOR_HOME": scratch},
                                capture_output=True, text=True, timeout=120)
        if result.returncode:
            raise RuntimeError(f"MCP Inspector CLI did not complete its scoped read (exit {result.returncode})")
        rows = json.loads(result.stdout)["result"]["structuredContent"]["result"]
        assert [row["id"] for row in rows] == [company]


def check_remote(url, provider, context, certificate, private_key, metadata, users, password, secret, introspection_secret):
    settings = OAuthResource(MCP_RESOURCE, ISSUER, metadata["introspection_endpoint"],
                             MCP_INTROSPECTION, introspection_secret)
    settings.client = provider.client
    server = uvicorn.Server(uvicorn.Config(remote_app(settings, url=url), host="127.0.0.1", port=15444,
                            ssl_certfile=certificate, ssl_keyfile=private_key, access_log=False))
    serving = Thread(target=server.run, daemon=True)
    serving.start()
    try:
        for _ in range(40):
            if server.started:
                break
            sleep(.25)
        assert server.started, "Remote MCP TLS fixture did not start"
        with provider.client() as transport:
            rejected = transport.post(MCP_RESOURCE)
            assert rejected.status_code == 401 and METADATA_PATH in rejected.headers["www-authenticate"]
            resource = transport.get(MCP_ORIGIN + METADATA_PATH)
            assert resource.status_code == 200 and resource.json()["resource"] == MCP_RESOURCE
        tokens = {name: mcp_token(provider, metadata, name, password, secret) for name in users}
        with provider.client() as transport:
            sample = transport.post(metadata["introspection_endpoint"],
                                    auth=(quote_plus(MCP_INTROSPECTION), quote_plus(introspection_secret)),
                                    data={"token": next(iter(tokens.values())), "token_type_hint": "access_token"})
            assert sample.status_code == 200, f"Introspection returned HTTP {sample.status_code}"
            claims = sample.json()
            assert claims.get("active") is True, "Provider did not authorize introspection for the configured resource audience"
            assert claims.get("aud") in (MCP_RESOURCE, [MCP_RESOURCE]), "Provider did not return an exclusive resource audience"
            assert READ_SCOPE in claims.get("scope", "").split(), "Provider did not include the read scope"
            assert claims.get("iss") == ISSUER, "Provider did not include the configured issuer"
            assert str(claims.get("token_type", "")).lower() == "bearer", "Provider did not identify a bearer access token"
            assert claims.get("sub"), "Provider did not include the bound user subject"

        async def inspect(name, company, token):
            headers = {"Authorization": "Bearer " + token}
            async with httpx.AsyncClient(verify=context, trust_env=False, headers=headers) as wire:
                async with streamable_http_client(MCP_RESOURCE, http_client=wire) as (reader, writer, sid):
                    async with ClientSession(reader, writer) as session:
                        await session.initialize()
                        assert sid() is None
                        result = await session.call_tool("list_companies", {})
                        assert not result.isError, f"Company read failed for {name}"
                        assert [row["id"] for row in result.structuredContent["result"]] == [company]

        async def both():
            await asyncio.gather(*(inspect(name, company, tokens[name]) for name, company in users.items()))

        asyncio.run(both())
        print("Official Python SDK completed concurrent TLS reads in two company scopes.", flush=True)
        first = next(iter(users))
        inspect_cli(certificate, tokens[first], users[first])
    finally:
        server.should_exit = True
        serving.join(timeout=10)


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
    client_secret, password, mcp_secret, introspection_secret = (token_urlsafe(32) for _ in range(4))
    subjects = {user: str(uuid4()) for user in ("synthetic-reviewer", "synthetic-unlinked", "synthetic-second")}
    registration = {"enabled": True, "protocol": "openid-connect", "publicClient": False,
                    "clientAuthenticatorType": "client-secret", "standardFlowEnabled": True,
                    "directAccessGrantsEnabled": False, "redirectUris": [REDIRECT],
                    "attributes": {"pkce.code.challenge.method": "S256", "id.token.signed.response.alg": "RS256"}}
    realm = {
        "realm": "fintessera-fixture", "enabled": True, "sslRequired": "all",
        "clients": [
            {**registration, "clientId": CLIENT, "secret": client_secret},
            {**registration, "clientId": MCP_CLIENT, "secret": mcp_secret, "defaultClientScopes": ["basic"],
             "optionalClientScopes": [READ_SCOPE]},
            {**registration, "clientId": MCP_INTROSPECTION, "secret": introspection_secret, "standardFlowEnabled": False},
        ],
        "clientScopes": [{"name": READ_SCOPE, "protocol": "openid-connect",
                          "attributes": {"include.in.token.scope": "true"},
                          "protocolMappers": [{"name": "MCP resource audience", "protocol": "openid-connect",
                              "protocolMapper": "oidc-audience-mapper",
                              "config": {"included.custom.audience": MCP_RESOURCE,
                                         "access.token.claim": "true", "introspection.token.claim": "true",
                                         "id.token.claim": "false"}},
                              {"name": "MCP company subject", "protocol": "openid-connect", "protocolMapper": "oidc-sub-mapper",
                               "config": {"access.token.claim": "true", "introspection.token.claim": "true"}}]}],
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
                second = provision(db, Namespace(name="Separate interoperability company", managed=True,
                                    start=date(2026, 1, 1), end=date(2026, 12, 31)))["workspace"]
                second_member = access.AccountInput(username="synthetic-second", password=token_urlsafe(32))
                access.administer(db, second, second_member.username, role="reviewer", operation="enroll", account=second_member)
                oidc.manage(db, provider, second, second_member.username, subjects[second_member.username], revoke=False)
            with provider.client() as linked_transport:
                linked = redeem(api, linked_transport, "synthetic-reviewer", password)
            assert linked.status_code == 200, f"OIDC exchange returned HTTP {linked.status_code}"
            headers = {"Authorization": "Bearer " + linked.json()["token"]}
            observed = api.get("/workspace", headers=headers).json()
            assert observed["id"] == company and observed["role"] == "reader"
            with provider.client() as unlinked_transport:
                unlinked = redeem(api, unlinked_transport, "synthetic-unlinked", password)
            assert unlinked.status_code == 403
            check_remote(url, provider, context, certificate, private_key, metadata,
                         {member.username: company, second_member.username: second}, password, mcp_secret,
                         introspection_secret)
            with sessions.begin() as db:
                oidc.manage(db, provider, company, member.username, subjects[member.username], revoke=True)
            assert api.get("/workspace", headers=headers).status_code == 401
        engine.dispose()
        print(json.dumps({"provider": IMAGE, "tls": "verified", "authorization_code_pkce": "passed",
                          "bound_company_reader": "passed", "unlinked_account_denied": "passed",
                          "local_session_revocation": "passed", "remote_mcp_network": "passed",
                          "concurrent_company_scope": "passed", "inspector_client": INSPECTOR}))
    finally:
        subprocess.run(["docker", "stop", "--time", "5", container], stdout=subprocess.DEVNULL, check=True)


if __name__ == "__main__":
    with TemporaryDirectory(prefix="fintessera-keycloak-") as location:
        verify(Path(location))
