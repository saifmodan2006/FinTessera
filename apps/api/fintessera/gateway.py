from contextlib import contextmanager
from datetime import date
import os
from uuid import UUID
from typing import Any

from mcp.server.fastmcp import FastMCP
from mcp.types import ToolAnnotations

from . import access, accounting_cases, agents, assistant, cash_flow, fixed_assets, foreign_bank, fx, inventory, ledger, migration_verify, planning, scheduler, settlements
from .db import database
from .connectors import capabilities
from .evidence_graph import report_sources, trace
from .exceptions import inbox
from .subledger import AgingReport, InvoiceDirection, aging, invoice_balances
from .procurement import PurchaseMatch, compare as compare_purchase
from .credits import CreditBalance, balances as credit_balances
from .statements import Statement, StatementReport, reconcile
from .workflows import runs as workflow_runs
from .workflows import close_package, get_run as get_workflow_run
from .ledger import authenticate, chart, readback, report, simulate, verification
from .models import Workspace
from .mcp_schemas import ChartAccount, Company, PostedEntry, Simulation, TrialBalance, Verification
from .schemas import Draft, Proposal


def server():
    token = os.environ.get("FINTESSERA_TOKEN")
    if not token:
        raise RuntimeError("Set FINTESSERA_TOKEN to a reader credential")
    _, sessions = database()
    legacy = os.environ.get("FINTESSERA_DISABLE_LEGACY_CREDENTIALS") != "1"
    with sessions() as db:
        principal = authenticate(db, token, legacy=legacy, api_only=True)

    @contextmanager
    def read():
        with sessions() as db:
            actor = authenticate(db, token, legacy=legacy, api_only=True)
            yield db, actor.tenant

    draft = (sessions, token, legacy) if (
        os.environ.get("FINTESSERA_MCP_ALLOW_DRAFTS") == "1" and isinstance(principal, access.Principal)
        and principal.scope == "journal:draft" and principal.role == "preparer") else None
    return tools_for(FastMCP("FinTessera"), read, draft=draft)


def tools_for(mcp, read, *, draft=None):
    read_only = ToolAnnotations(readOnlyHint=True, destructiveHint=False, openWorldHint=False)

    @mcp.tool(annotations=read_only, structured_output=True)
    def list_companies() -> list[Company]:
        """List the company this credential can access."""
        with read() as (db, tenant):
            workspace = db.get(Workspace, tenant)
            return [{"id": workspace.id, "name": workspace.name, "currency": workspace.currency,
                     "synthetic": workspace.synthetic}]

    @mcp.tool(annotations=read_only, structured_output=True)
    def list_accounting_checks() -> list[dict[str, Any]]:
        """Discover the authorized deterministic accounting checks."""
        with read():
            return agents.catalog()

    @mcp.tool(annotations=read_only, structured_output=True)
    def list_accounting_check_skills() -> list[dict[str, str]]:
        """Discover the portable skills associated with built-in reader checks."""
        with read():
            return [{"check": name, "skill": skill, "permission": "ledger:read"}
                    for name, skill in assistant.SKILLS.items()]

    @mcp.tool(annotations=read_only, structured_output=True)
    def inspect_connector(connector: str) -> dict[str, Any]:
        """Inspect a connector's supported operations and recorded verification scope."""
        with read():
            item = next((item for item in capabilities() if item["id"] == connector), None)
            if item is None:
                return {"status": "unsupported", "connector": connector}
            return {"status": "catalogued", **item}

    @mcp.tool(annotations=read_only, structured_output=True)
    def verify_accounting_migration(comparison: migration_verify.Comparison) -> dict[str, Any]:
        """Compare two supplied normalized exports without writing to either ledger."""
        with read():
            return migration_verify.compare(comparison)

    @mcp.tool(annotations=read_only, structured_output=True)
    def run_accounting_check(name: str) -> dict[str, Any]:
        """Run one catalogued check on this tenant and return its findings."""
        with read() as (db, tenant):
            return agents.run_for_workspace(db, tenant, name)

    @mcp.tool(annotations=read_only, structured_output=True)
    def get_report_evidence(through: date | None = None) -> dict[str, Any]:
        """Return report balances and a bounded set of contributing journal lines."""
        with read() as (db, tenant):
            return report_sources(db, tenant, through)

    @mcp.tool(annotations=read_only, structured_output=True)
    def get_cash_flow(start: date, end: date, policy_version: int | None = None) -> dict[str, Any]:
        """Read reconciled direct-method cash flow and journal classification exceptions."""
        with read() as (db, tenant):
            return cash_flow.statement(db, tenant, start, end, policy_version)

    @mcp.tool(annotations=read_only, structured_output=True)
    def get_fixed_asset_report(through: date) -> dict[str, Any]:
        """Read the dated company asset register and reconcile control balances to posted journals."""
        with read() as (db, tenant):
            return fixed_assets.report(db, tenant, through)

    @mcp.tool(annotations=read_only, structured_output=True)
    def get_asset_schedule(asset_id: UUID, through: date) -> dict[str, Any]:
        """Read a company's asset policy, depreciation schedule and posted evidence."""
        with read() as (db, tenant):
            return fixed_assets.asset_schedule(db, tenant, str(asset_id), through)

    @mcp.tool(annotations=read_only, structured_output=True)
    def get_inventory_valuation(through: date, sku: inventory.Code | None = None) -> dict[str, Any]:
        """Read posted moving-average inventory, warehouse quantities and ledger reconciliation."""
        with read() as (db, tenant):
            return inventory.report(db, tenant, through, sku)

    @mcp.tool(annotations=read_only, structured_output=True)
    def list_accounting_cases(state: accounting_cases.State | None = None) -> list[dict[str, Any]]:
        """List the company's accounting exceptions and current assignment state."""
        with read() as (db, tenant):
            return accounting_cases.queue(db, tenant, state=state)

    @mcp.tool(annotations=read_only, structured_output=True)
    def get_foreign_bank_activity(start: date, end: date) -> dict[str, Any]:
        """Read original-currency bank amounts and verified INR conversion evidence for the company."""
        with read() as (db, tenant):
            return foreign_bank.review(db, tenant, start, end)

    @mcp.tool(annotations=read_only, structured_output=True)
    def get_stripe_payout(payout_id: settlements.StripePayoutID) -> dict[str, Any]:
        """Read the company's recorded Stripe payout, bank match and verified journal evidence."""
        with read() as (db, tenant):
            return settlements.payout_batch(db, tenant, payout_id)

    @mcp.tool(annotations=read_only, structured_output=True)
    def get_budget_variance(budget: str, version: int, month: int | None = None) -> dict[str, Any]:
        """Compare one saved budget version with posted actuals and the corresponding prior-year period."""
        with read() as (db, tenant):
            return planning.variance(db, tenant, budget, version, month)

    @mcp.tool(annotations=read_only, structured_output=True)
    def get_cash_forecast(request: planning.Forecast) -> dict[str, Any]:
        """Project invoice receipts and payments using explicit scenario assumptions."""
        with read() as (db, tenant):
            return planning.forecast(db, tenant, request)

    @mcp.tool(annotations=read_only, structured_output=True)
    def get_chart_of_accounts() -> list[ChartAccount]:
        """Read account codes and classification."""
        with read() as (db, tenant):
            return [{"code": item.code, "name": item.name, "kind": item.kind} for item in chart(db, tenant)]

    @mcp.tool(annotations=read_only, structured_output=True)
    def get_ledger(journal_id: UUID) -> PostedEntry:
        """Read a posted journal and its persisted lines by UUID."""
        with read() as (db, tenant):
            return readback(db, tenant, str(journal_id))

    @mcp.tool(annotations=read_only, structured_output=True)
    def get_trial_balance(through: date | None = None) -> TrialBalance:
        """Read the balanced trial balance and statement totals in INR minor units."""
        with read() as (db, tenant):
            return report(db, tenant, through)

    @mcp.tool(annotations=read_only, structured_output=True)
    def simulate_transaction(proposal: Proposal) -> Simulation:
        """Validate and simulate an INR journal without writing any records."""
        with read() as (db, tenant):
            return simulate(db, tenant, proposal)

    @mcp.tool(annotations=read_only, structured_output=True)
    def verify_posted_voucher(journal_id: UUID) -> Verification:
        """Compare a persisted journal with its approved proposal and source evidence."""
        with read() as (db, tenant):
            return verification(db, tenant, str(journal_id))

    @mcp.tool(annotations=read_only, structured_output=True)
    def list_posted_invoices(through: date | None = None) -> list[dict[str, Any]]:
        """List posted invoice balances and applied payments visible to this workspace."""
        with read() as (db, tenant):
            return invoice_balances(db, tenant, through)

    @mcp.tool(annotations=read_only, structured_output=True)
    def get_invoice_aging(direction: InvoiceDirection, as_of: date) -> AgingReport:
        """Report payable or receivable aging in INR minor units as of an explicit date."""
        with read() as (db, tenant):
            return aging(db, tenant, direction, as_of)

    @mcp.tool(annotations=read_only, structured_output=True)
    def get_credit_balances(as_of: date, direction: InvoiceDirection | None = None) -> list[CreditBalance]:
        """Review posted INR advances and unapplied credit notes at the requested date."""
        with read() as (db, tenant):
            return credit_balances(db, tenant, as_of, direction)

    @mcp.tool(annotations=read_only, structured_output=True)
    def reconcile_counterparty_statement(statement: Statement) -> StatementReport:
        """Compare a supplier or customer open-item statement in INR at its reporting date."""
        with read() as (db, tenant):
            return reconcile(db, tenant, statement)

    @mcp.tool(annotations=read_only, structured_output=True)
    def compare_purchase_documents(documents: PurchaseMatch) -> dict[str, Any]:
        """Compare supplied purchase, receipt and invoice lines and report review exceptions."""
        with read():
            return compare_purchase(documents)

    @mcp.tool(annotations=read_only, structured_output=True)
    def list_exceptions() -> list[dict[str, str]]:
        """Read open document, bank and approval items."""
        with read() as (db, tenant):
            return inbox(db, tenant)

    @mcp.tool(annotations=read_only, structured_output=True)
    def get_evidence_graph(journal_id: UUID) -> dict[str, Any]:
        """Trace a journal to approvals, invoice allocations and reconciliation records."""
        with read() as (db, tenant):
            return trace(db, tenant, str(journal_id))

    @mcp.tool(annotations=read_only, structured_output=True)
    def list_workflow_runs() -> list[dict[str, Any]]:
        """Read versioned workflow checkpoints and outputs."""
        with read() as (db, tenant):
            return workflow_runs(db, tenant)

    @mcp.tool(annotations=read_only, structured_output=True)
    def get_close_package(workflow_run_id: UUID) -> dict[str, Any]:
        """Read a saved month-end package and check whether its evidence is current."""
        with read() as (db, tenant):
            return close_package(db, tenant, get_workflow_run(db, tenant, str(workflow_run_id)))

    @mcp.tool(annotations=read_only, structured_output=True)
    def list_connector_capabilities() -> list[dict[str, Any]]:
        """Read supported connector operations and their verification level."""
        with read():
            return capabilities()

    @mcp.tool(annotations=read_only, structured_output=True)
    def quote_foreign_amount(quote: fx.Quote) -> dict[str, Any]:
        """Convert a supported currency to INR using the tenant's exact dated rate."""
        with read() as (db, tenant):
            return fx.convert(db, tenant, quote)

    @mcp.tool(annotations=read_only, structured_output=True)
    def list_workflow_schedules() -> list[dict[str, Any]]:
        """Read recurring schedules owned by the authenticated workspace."""
        with read() as (db, tenant):
            return scheduler.list_schedules(db, tenant)

    if draft is not None:
        sessions, token, legacy = draft
        @mcp.tool(annotations=ToolAnnotations(readOnlyHint=False, destructiveHint=False,
                                               openWorldHint=False), structured_output=True)
        def prepare_journal_draft(draft: Draft) -> dict[str, Any]:
            """Simulate an INR journal and save a pending proposal for a separate human."""
            with sessions.begin() as db:
                actor = authenticate(db, token, legacy=legacy, api_only=True)
                if not isinstance(actor, access.Principal) or actor.scope != "journal:draft":
                    raise ledger.LedgerError("The credential does not allow journal drafting", 403)
                preview = ledger.simulate(db, actor.tenant, draft.proposal)
                proposal = ledger.prepare(db, actor, f"manual:{draft.reference.casefold()}", draft.proposal,
                                          {"kind": "manual", "reference": draft.reference, "channel": "mcp"})
                return {"id": proposal.id, "digest": proposal.digest, "status": proposal.status, "preview": preview}

    return mcp


def main():
    server().run(transport="stdio")
