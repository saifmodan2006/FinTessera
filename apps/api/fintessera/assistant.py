"""Build and execute workspace-scoped plans over the accounting agent catalog."""
from time import time
import re
from typing import Annotated
from uuid import UUID, uuid4

from pydantic import Field, ValidationError
from sqlalchemy import ForeignKey, Index, JSON, String, BigInteger, select, update
from sqlalchemy.orm import Mapped, mapped_column

from . import access, agents, providers
from .ledger import LedgerError, digest
from .models import Base, Workspace
from .schemas import Input


class ConversationRun(Base):
    __tablename__ = "assistant_runs"
    tenant: Mapped[str] = mapped_column(ForeignKey("workspaces.id"), primary_key=True)
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    owner: Mapped[str] = mapped_column(String(80))
    request: Mapped[str] = mapped_column(String(1000))
    status: Mapped[str] = mapped_column(String(16))
    details: Mapped[dict] = mapped_column(JSON)
    created: Mapped[int] = mapped_column(BigInteger)
    __table_args__ = (Index("ix_assistant_runs_owner", "tenant", "owner", "created"),)


class Task(Input):
    request: Annotated[str, Field(min_length=3, max_length=1000)]
    provider: Annotated[str, Field(pattern=r"^[a-z][a-z0-9-]{0,23}$")] = "deterministic"
    synthetic_consent: Annotated[bool, Field(strict=True)] = False
    previous: UUID | None = None


class Selection(Input):
    agents: Annotated[list[str], Field(min_length=0, max_length=4)]


SKILLS = {
    "invoice-intake": "invoice-document-review",
    "workflow-recovery": "scheduled-workflow-review",
    "bank-reconciliation": "bank-reconciliation",
    "accounts-payable": "payment-allocation",
    "accounts-receivable": "payment-allocation",
    "month-end-review": "month-end-review",
    "audit": "trial-balance",
    "financial-reporting": "trial-balance",
    "duplicate-review": "duplicate-detection",
    "report-evidence": "report-evidence",
    "expense-movement": "trial-balance",
    "foreign-exposure": "foreign-settlement",
    "source-integrity": "voucher-readback-verification",
}
ROUTES = {
    "invoice-intake": r"purchase invoice|invoice intake|process.{0,24}invoice|document (review|intelligence)|receipt",
    "workflow-recovery": r"workflow|recover(y|ies)",
    "bank-reconciliation": r"reconcil.{0,40}bank|bank (reconcil|statement|feed)|unmatched bank",
    "accounts-payable": r"payable|outstanding (vendor|supplier)|vendor (balance|reconcil)|supplier payments",
    "accounts-receivable": r"receivable|outstanding (customer|client)|customer (payment|balance|reconcil)",
    "month-end-review": r"month[- ]end|close (the )?(books|month)|closing checklist",
    "audit": r"trial balance|audit|ledger discrepanc|discrepanc.{0,24}ledger|journal entries",
    "financial-reporting": r"financial (report|statement|result)|balance sheet|profit and loss|income statement",
    "duplicate-review": r"duplicat",
    "report-evidence": r"evidence.{0,50}(report|statement)|report evidence",
    "expense-movement": r"expense.{0,35}(increas|decreas|change|trend)|compare.{0,18}expense",
    "foreign-exposure": r"foreign (currency|exposure|settlement|invoice)|fx (exposure|settlement)",
    "source-integrity": r"verif.{0,32}(journal|voucher|post)|journal (integrity|readback)",
}


def catalog(db, actor):
    options = [{"id": "deterministic", "model": None}]
    if db.get(Workspace, actor.tenant).synthetic:
        options.extend({"id": item.id, "model": item.model} for item in providers.configured())
    return options


def owner(actor):
    namespace = "member" if isinstance(actor, access.Principal) else "legacy"
    return digest([namespace, actor.name])


def history(db, actor):
    rows = db.scalars(select(ConversationRun).where(ConversationRun.tenant == actor.tenant,
                     ConversationRun.owner == owner(actor)).order_by(ConversationRun.created.desc(),
                     ConversationRun.id.desc()).limit(10))
    return [{"id": row.id, "request": row.request, "status": row.status, "created": row.created} for row in rows]


def find(db, actor, run_id):
    row = db.get(ConversationRun, (actor.tenant, str(run_id)))
    if row is None or row.owner != owner(actor):
        raise LedgerError("Assistant run not found", 404)
    return row


def view(row):
    return {"id": row.id, "request": row.request, "status": row.status,
            "created": row.created, **row.details}


def validated(args):
    try:
        selected = Selection.model_validate(args).agents
    except ValidationError:
        raise providers.ProviderError("provider_invalid_selection") from None
    if len(set(selected)) != len(selected) or any(name not in agents.AGENTS for name in selected):
        raise providers.ProviderError("provider_invalid_selection")
    return selected


def create(db, actor, task):
    request = task.request
    previous_steps = []
    if task.previous:
        previous_steps = [step["agent"] for step in find(db, actor, task.previous).details["steps"]]
    selected = [name for name, pattern in ROUTES.items() if re.search(pattern, request, re.IGNORECASE)][:4]
    if not selected and re.fullmatch(r"(rerun|repeat|run again)[. ]*", request, re.IGNORECASE):
        selected = previous_steps

    inference = {"requested_provider": task.provider, "provider": "deterministic",
                 "model": None, "model_calls": 0, "usage": {}}
    if task.provider != "deterministic":
        if not db.get(Workspace, actor.tenant).synthetic or not task.synthetic_consent:
            raise LedgerError("Provider planning requires explicit consent in a synthetic workspace", 403)
        provider = next((p for p in providers.configured() if p.id == task.provider), None)
        if not provider:
            raise LedgerError("The requested provider is unavailable", 422)
        schema = Selection.model_json_schema()
        schema["properties"]["agents"]["items"]["enum"] = list(agents.AGENTS)
        tool_catalog = "\n".join(f"{name}: {agent.purpose}" for name, agent in agents.AGENTS.items())
        message = f"Available checks:\n{tool_catalog}\nPrior checks: {', '.join(previous_steps)}\nRequest: {request}"
        try:
            args, usage, elapsed = providers.suggest(provider, message, schema)
            selected = validated(args)
            inference.update(provider=provider.id, model=provider.model, model_calls=1,
                             usage=usage, elapsed_ms=elapsed)
        except providers.ProviderError as exc:
            inference.update(fallback=str(exc), model_calls=int(str(exc) != "provider_busy"))

    steps = [{
        "agent": name, "purpose": agents.AGENTS[name].purpose,
        "tool": agents.AGENTS[name].tool, "skill": SKILLS[name],
        "mcp_tool": "run_accounting_check",
    } for name in selected]
    row = ConversationRun(
        tenant=actor.tenant, id=str(uuid4()), owner=owner(actor), request=request, created=int(time()),
        status="proposed" if steps else "needs_clarification",
        details={"steps": steps, "inference": inference, "previous": str(task.previous) if task.previous else None,
                 "accounting_impact": "Workspace records are read. Ledger balances remain unchanged.",
                 "approval": "Review the plan before running these checks. Use the relevant workspace workflow for any accounting changes.",
                 "clarification": None if steps else "Specify an accounting check, such as outstanding customer payments or the trial balance."},
    )
    db.add(row)
    return view(row)


def execute(db, actor, run_id):
    row = find(db, actor, run_id)
    if row.status in ("completed", "review_required"):
        return view(row)
    if row.status != "proposed":
        raise LedgerError("This conversation has no executable plan", 409)

    claimed = db.execute(update(ConversationRun).where(
        ConversationRun.tenant == actor.tenant, ConversationRun.owner == row.owner,
        ConversationRun.id == row.id, ConversationRun.status == "proposed",
    ).values(status="executing").execution_options(synchronize_session=False))
    if not claimed.rowcount:
        db.refresh(row)
        return view(row)

    results = []
    for step in row.details["steps"]:
        try:
            results.append(agents.run(db, actor, step["agent"]))
        except LedgerError:
            results.append({"agent": step["agent"], "tool": step["tool"],
                            "result": {"escalate": True, "error": "Check could not complete"}})
    review = [result["agent"] for result in results if result["result"]["escalate"]]
    row.status = "review_required" if review else "completed"
    row.details = {**row.details, "results": results, "review": review, "completed": int(time())}
    return view(row)
