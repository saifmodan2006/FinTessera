import asyncio
from time import time
from urllib.parse import parse_qs

import httpx
from fastapi.testclient import TestClient
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client

from fintessera import access, oidc, organizations
from fintessera.db import database, migrate
from fintessera.remote_mcp import METADATA_PATH, READ_SCOPE, OAuthResource, remote_app
from tests.test_access_preview import bearer, enroll
from tests.test_accounting import url
from tests.test_organizations import company


def test_remote_resource_discovery_and_concurrent_company_reads(url, monkeypatch):
    origin = "https://mcp.example.test"
    issuer = "https://issuer.example.test/synthetic"
    settings = OAuthResource(origin + "/mcp", issuer, issuer + "/introspection", "resource-server", "synthetic-secret")
    provider = oidc.Provider(issuer, issuer + "/authorize", issuer + "/token", issuer + "/jwks",
                             "https://books.example.test/api/books/auth/oidc/callback", "web", "synthetic-secret")
    engine, sessions = database(url)
    migrate(engine)
    companies = {}
    with sessions.begin() as db:
        for label in ("north", "south"):
            organization = organizations.create(db, f"Firm {label}").id
            tenant = company(db, f"Company {label}", organization)
            companies[label] = tenant
            enroll(db, tenant, "portfolio-reader", "reviewer")
            oidc.manage(db, provider, tenant, "portfolio-reader", label, revoke=False)

    inactive = set()

    def introspection(request):
        assert str(request.url) == settings.introspection_url and request.method == "POST"
        assert request.headers.get("authorization", "").startswith("Basic ")
        fields = parse_qs(request.content.decode())
        assert fields["token_type_hint"] == ["access_token"]
        token = fields["token"][0]
        claims = {"active": token not in inactive, "sub": "north", "iss": issuer, "aud": [settings.resource],
                  "scope": READ_SCOPE, "exp": int(time()) + 90, "token_type": "Bearer"}
        overrides = {
            "fixture-south": {"sub": "south"},
            "fixture-audience": {"aud": "https://other.example.test/mcp"},
            "fixture-expired": {"exp": int(time()) - 1},
            "fixture-scope": {"scope": "other:read"},
            "fixture-unbound": {"sub": "unknown"},
            "fixture-issuer": {"iss": "https://other.example.test"},
        }
        if token != "fixture-north" and token not in overrides:
            return httpx.Response(200, json={"active": False})
        claims.update(overrides.get(token, {}))
        return httpx.Response(200, json=claims)

    monkeypatch.setattr(settings, "client", lambda: httpx.Client(transport=httpx.MockTransport(introspection)))
    app = remote_app(settings, url=url)
    with TestClient(app, base_url=origin) as http:
        unauthorized = http.post("/mcp")
        assert unauthorized.status_code == 401
        assert unauthorized.json() == {"error": "invalid_token"}
        assert 'resource_metadata="' + origin + METADATA_PATH + '"' in unauthorized.headers["www-authenticate"]
        assert http.get(METADATA_PATH).json() == {
            "resource": settings.resource, "authorization_servers": [issuer],
            "scopes_supported": [READ_SCOPE], "bearer_methods_supported": ["header"],
        }
        for label in ("audience", "expired", "unbound", "issuer"):
            assert http.post("/mcp", headers=bearer("fixture-" + label)).status_code == 401
        scope = http.post("/mcp", headers=bearer("fixture-scope"))
        assert scope.status_code == 403 and scope.json() == {"error": "insufficient_scope"}
        assert http.get("http://mcp.example.test" + METADATA_PATH).status_code == 403
        assert http.get(METADATA_PATH, headers={"Host": "other.example.test"}).status_code == 403
        assert http.get(METADATA_PATH, headers={"Origin": "https://other.example.test"}).status_code == 403

        async def inspect(label):
            headers = bearer("fixture-" + label)
            async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), headers=headers) as wire:
                async with streamable_http_client(settings.resource, http_client=wire) as (reader, writer, sid):
                    async with ClientSession(reader, writer) as session:
                        await session.initialize()
                        assert sid() is None
                        tools = (await session.list_tools()).tools
                        assert len(tools) == 33 and all(tool.annotations.readOnlyHint for tool in tools)
                        result = await session.call_tool("list_companies", {})
                        assert not result.isError
                        assert [row["name"] for row in result.structuredContent["result"]] == [f"Company {label}"]

        async def concurrently():
            await asyncio.gather(inspect("north"), inspect("south"))

        http.portal.call(concurrently)
        inactive.add("fixture-north")
        assert http.post("/mcp", headers=bearer("fixture-north")).status_code == 401
        with sessions.begin() as db:
            access.administer(db, companies["south"], "portfolio-reader", operation="disable")
        assert http.post("/mcp", headers=bearer("fixture-south")).status_code == 401
    engine.dispose()
