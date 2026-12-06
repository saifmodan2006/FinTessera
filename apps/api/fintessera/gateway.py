from contextlib import contextmanager
from datetime import date
import os
from uuid import UUID
from typing import Any

from mcp.server.fastmcp import FastMCP
from mcp.types import ToolAnnotations

from .db import database
from .connectors import capabilities
from .evidence_graph import trace
from .exceptions import inbox
from .subledger import invoice_balances
from .workflows import runs as workflow_runs
from .ledger import authenticate, chart, readback, report, simulate, verification
from .models import Workspace
from .mcp_schemas import ChartAccount, Company, PostedEntry, Simulation, TrialBalance, Verification
from .schemas import Proposal


def server():
    token = os.environ.get("FINTESSERA_TOKEN")
    if not token:
        raise RuntimeError("Set FINTESSERA_TOKEN to a reader credential")
    _, sessions = database()
    with sessions() as db:
        tenant = authenticate(db, token).tenant
    mcp = FastMCP("FinTessera")
    read_only = ToolAnnotations(readOnlyHint=True, destructiveHint=False, openWorldHint=False)

    @contextmanager
    def read():
        with sessions() as db:
            authenticate(db, token)
            yield db

    @mcp.tool(annotations=read_only, structured_output=True)
    def list_companies() -> list[Company]:
        """List the company this credential can access."""
        with read() as db:
            workspace = db.get(Workspace, tenant)
            return [{"id": workspace.id, "name": workspace.name, "currency": workspace.currency,
                     "synthetic": workspace.synthetic}]

    @mcp.tool(annotations=read_only, structured_output=True)
    def get_chart_of_accounts() -> list[ChartAccount]:
        """Read account codes and classification."""
        with read() as db:
            return [{"code": item.code, "name": item.name, "kind": item.kind} for item in chart(db, tenant)]

    @mcp.tool(annotations=read_only, structured_output=True)
    def get_ledger(journal_id: UUID) -> PostedEntry:
        """Read a posted journal and its persisted lines by UUID."""
        with read() as db:
            return readback(db, tenant, str(journal_id))

    @mcp.tool(annotations=read_only, structured_output=True)
    def get_trial_balance(through: date | None = None) -> TrialBalance:
        """Read the balanced trial balance and statement totals in INR minor units."""
        with read() as db:
            return report(db, tenant, through)

    @mcp.tool(annotations=read_only, structured_output=True)
    def simulate_transaction(proposal: Proposal) -> Simulation:
        """Validate and simulate an INR journal without writing any records."""
        with read() as db:
            return simulate(db, tenant, proposal)

    @mcp.tool(annotations=read_only, structured_output=True)
    def verify_posted_voucher(journal_id: UUID) -> Verification:
        """Compare a persisted journal with its approved proposal and source evidence."""
        with read() as db:
            return verification(db, tenant, str(journal_id))

    @mcp.tool(annotations=read_only, structured_output=True)
    def list_posted_invoices(through: date | None = None) -> list[dict[str, Any]]:
        """List posted invoice balances and applied payments visible to this workspace."""
        with read() as db:
            return invoice_balances(db, tenant, through)

    @mcp.tool(annotations=read_only, structured_output=True)
    def list_exceptions() -> list[dict[str, str]]:
        """Read open document, bank and approval items."""
        with read() as db:
            return inbox(db, tenant)

    @mcp.tool(annotations=read_only, structured_output=True)
    def get_evidence_graph(journal_id: UUID) -> dict[str, Any]:
        """Trace a journal to approvals, invoice allocations and reconciliation records."""
        with read() as db:
            return trace(db, tenant, str(journal_id))

    @mcp.tool(annotations=read_only, structured_output=True)
    def list_workflow_runs() -> list[dict[str, Any]]:
        """Read versioned workflow checkpoints and outputs."""
        with read() as db:
            return workflow_runs(db, tenant)

    @mcp.tool(annotations=read_only, structured_output=True)
    def list_connector_capabilities() -> list[dict[str, Any]]:
        """Read supported connector operations and their verification level."""
        with read():
            return capabilities()

    return mcp


def main():
    server().run(transport="stdio")
