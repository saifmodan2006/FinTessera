import asyncio
from argparse import Namespace
from datetime import date
from time import time

import httpx
from fastapi.testclient import TestClient
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client

from fintessera import access, ledger
from fintessera.api import create_app
from fintessera.cli import provision
from fintessera.db import database
from fintessera.http_gateway import http_app
from tests.test_access_preview import bearer, enroll
from tests.test_accounting import url


BASE = "http://127.0.0.1:8089"


def test_http_mcp_reader_auth_scope_revocation_and_protocol(url, monkeypatch):
    monkeypatch.setenv("FINTESSERA_MCP_ALLOW_DRAFTS", "1")
    _, sessions = database(url)
    tokens = {}
    with TestClient(create_app(url)):
        with sessions.begin() as db:
            for name in ("Synthetic North", "Synthetic South"):
                tenant = provision(db, Namespace(name=name, managed=True, start=date(2026, 1, 1),
                                                 end=date(2026, 12, 31)))["workspace"]
                enroll(db, tenant, "reader-user", "reviewer")
                tokens[name] = access.administer(db, tenant, "reader-user", operation="api", days=1)["token"]
            enroll(db, tenant, "draft-user", "accountant")
            draft = access.administer(db, tenant, "draft-user", operation="draft-api", days=1)["token"]

    app = http_app(url=url)
    north = bearer(tokens["Synthetic North"])
    with TestClient(app, base_url=BASE) as http:
        assert http.post("/mcp").status_code == 401
        assert http.post("/mcp", headers=bearer("ledger-reader")).status_code == 401
        assert http.post("/mcp", headers=bearer(draft)).status_code == 403
        assert http.post("/mcp", headers={**north, "Origin": "https://unrelated.example.test"}).status_code == 403
        assert http.post("/mcp", headers={**north, "Host": "unrelated.example.test"}).status_code == 403

        async def inspect(name, token):
            async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app),
                                         headers={**bearer(token), "Origin": BASE}) as wire:
                async with streamable_http_client(BASE + "/mcp", http_client=wire) as (reader, writer, session_id):
                    async with ClientSession(reader, writer) as session:
                        assert (await session.initialize()).serverInfo.name == "FinTessera"
                        assert session_id() is None
                        catalog = (await session.list_tools()).tools
                        assert len(catalog) == 25 and all(tool.annotations.readOnlyHint for tool in catalog)
                        companies = await session.call_tool("list_companies", {})
                        assert not companies.isError, companies
                        assert [row["name"] for row in companies.structuredContent["result"]] == [name]
                        assert (await session.call_tool("prepare_journal_draft", {})).isError

        async def concurrently():
            await asyncio.gather(*(inspect(name, token) for name, token in tokens.items()))

        http.portal.call(concurrently)
        with sessions.begin() as db:
            db.get(access.AccessSession, ledger.token_hash(tokens["Synthetic North"])).revoked_at = int(time())
        assert http.post("/mcp", headers=north).status_code == 401
