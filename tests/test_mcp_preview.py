import asyncio
from argparse import Namespace
from datetime import date
import os
import sys

from fastapi.testclient import TestClient
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

from fintessera import access
from fintessera.api import create_app
from fintessera.cli import provision
from fintessera.db import database
from tests.test_access_preview import bearer, enroll
from tests.test_accounting import url


def test_opt_in_mcp_can_draft_but_cannot_post(url):
    _, sessions = database(url)
    with TestClient(create_app(url)) as client:
        with sessions.begin() as db:
            tenant = provision(db, Namespace(name="MCP synthetic scope", start=date(2026, 4, 1),
                               end=date(2027, 3, 31), managed=True))["workspace"]
            enroll(db, tenant, "mcp-drafts", "accountant")
            granted = access.administer(db, tenant, "mcp-drafts", operation="draft-api", days=1)
        token = granted["token"]
        # HTTP service does not treat this scoped token as a general accounting operator.
        assert client.post("/bank/import", headers={**bearer(token), "Content-Type": "text/csv"},
                           content=b"reference,booked,amount,memo\nA,2026-07-08,1.00,x").status_code == 403

        async def use_gateway():
            params = StdioServerParameters(command=sys.executable, args=["-m", "fintessera", "mcp"],
                                           env={**os.environ, "FINTESSERA_DATABASE_URL": url,
                                                "FINTESSERA_TOKEN": token, "FINTESSERA_MCP_ALLOW_DRAFTS": "1"})
            async with stdio_client(params) as (reader, writer):
                async with ClientSession(reader, writer) as session:
                    await session.initialize()
                    items = (await session.list_tools()).tools
                    assert any(item.name == "prepare_journal_draft" and not item.annotations.readOnlyHint for item in items)
                    assert all(item.name not in ("execute_approved_voucher", "approve_journal") for item in items)
                    result = await session.call_tool("prepare_journal_draft", {"draft": {"reference": "MCP-01",
                        "proposal": {"booked": "2026-07-08", "memo": "MCP preview", "lines": [
                            {"account": "1000", "debit": 100}, {"account": "3000", "credit": 100}]}}})
                    assert not result.isError, result
                    return result.structuredContent

        draft = asyncio.run(use_gateway())
        assert draft["status"] == "pending"
        run_path = f"/runs/{draft['id']}"
        assert client.get(run_path, headers=bearer(token)).json()["journal_id"] is None
        assert client.post(run_path + "/approve", headers=bearer(token),
                           json={"digest": draft["digest"]}).status_code == 403
        assert client.get("/journals", headers=bearer(token)).json() == []
