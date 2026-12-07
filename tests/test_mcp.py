import asyncio
import os
import sys

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
from fastapi.testclient import TestClient

from fintessera.api import create_app
from tests.test_migration_verify import sample as migration_sample
from tests.test_procurement import purchase_example


def test_mcp_stdio_discovery_and_execution(tmp_path):
    url = f"sqlite:///{tmp_path / 'mcp.db'}"
    with TestClient(create_app(url, demo=True)):
        pass
    params = StdioServerParameters(command=sys.executable, args=["-m", "fintessera"],
                                   env={**os.environ, "FINTESSERA_DATABASE_URL": url,
                                        "FINTESSERA_TOKEN": "ledger-reader"})
    params.args += ["mcp"]

    async def check():
        async with stdio_client(params) as (reader, writer):
            async with ClientSession(reader, writer) as session:
                init = await session.initialize()
                assert init.serverInfo.name == "FinTessera"
                tools = (await session.list_tools()).tools
                assert len(tools) == 23
                assert {"list_posted_invoices", "list_exceptions", "get_evidence_graph"} <= {tool.name for tool in tools}
                assert not (await session.call_tool("list_exceptions", {})).isError
                assert all(tool.annotations.readOnlyHint for tool in tools)
                aging = await session.call_tool("get_invoice_aging", {"direction": "sale", "as_of": "2026-07-12"})
                assert not aging.isError
                credits = await session.call_tool("get_credit_balances", {"as_of": "2026-07-12"})
                assert not credits.isError and credits.structuredContent["result"] == []
                assert aging.structuredContent["outstanding_minor"] == 0
                assert (await session.call_tool("get_invoice_aging", {"direction": "all"})).isError
                matched = await session.call_tool("compare_purchase_documents", {"documents": purchase_example()})
                assert not matched.isError
                assert matched.structuredContent["status"] == "matched"
                statement = await session.call_tool("reconcile_counterparty_statement", {"statement": {
                    "party": "Unrecorded Supplier", "direction": "purchase", "as_of": "2026-07-12", "currency": "INR",
                    "lines": [{"invoice": "EXT-1", "outstanding_minor": 500}],
                }})
                assert not statement.isError
                assert statement.structuredContent["lines"][0]["status"] == "statement_only"
                assert not (await session.call_tool("list_accounting_checks", {})).isError
                assert not (await session.call_tool("list_accounting_check_skills", {})).isError
                connector = await session.call_tool("inspect_connector", {"connector": "erpnext"})
                assert connector.structuredContent["verification"] == "HTTP contract fixtures only"
                assert not (await session.call_tool("get_report_evidence", {})).isError
                migration = await session.call_tool("verify_accounting_migration", {"comparison": {
                    "source": migration_sample(), "target": migration_sample(),
                }})
                assert not migration.isError and migration.structuredContent["status"] == "matched"
                audited = await session.call_tool("run_accounting_check", {"name": "audit"})
                assert audited.structuredContent["result"]["balanced"] is True
                result = await session.call_tool("get_trial_balance", {})
                assert not result.isError
                data = result.structuredContent
                assert data["debits"] == data["credits"] > 0
                invalid = await session.call_tool("get_ledger", {"journal_id": "not-a-uuid"})
                assert invalid.isError
                denied = await session.call_tool("execute_approved_voucher", {})
                assert denied.isError

    asyncio.run(check())
