"""Build and execute workspace-scoped plans over the accounting agent catalog."""
from time import monotonic, time
import json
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


class PlanStep(Input):
    agent: str
    purpose: str
    tool: str
    skill: str
    mcp_tool: str = "run_accounting_check"


SKILLS = {
    "credit-register-review": "advance-credit-review",
    "invoice-intake": "invoice-document-review",
    "workflow-recovery": "scheduled-workflow-review",
    "bank-reconciliation": "bank-reconciliation",
    "accounts-payable": "accounts-payable-review",
    "accounts-receivable": "accounts-receivable-review",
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
    "credit-register-review": r"\b(?:credit register|unapplied credits?|unallocated advances?|(?:customer|supplier) advances?|credit notes?)\b",
    "invoice-intake": r"purchase invoice|invoice intake|process.{0,24}invoice|document (review|intelligence)|receipt",
    "workflow-recovery": r"workflow|recover(y|ies)",
    "bank-reconciliation": r"reconcil.{0,40}bank|bank (reconcil|statement|feed)|unmatched bank",
    "accounts-payable": r"payable|outstanding (vendor|supplier)|vendor (balance|reconcil)|supplier payments",
    "accounts-receivable": r"receivable|outstanding (customer|client)|customer (payment|balance|reconcil)",
    "month-end-review": r"month[- ]end|close (the )?(books|month)|closing checklist",
    "audit": r"trial balance|audit|ledger discrepanc|discrepanc.{0,24}ledger|journal entries",
    "financial-reporting": r"financial (report|statement|result)|balance sheet|profit and loss|income statement",
    "duplicate-review": r"duplicat",
    "report-evidence": r"evidence.{0,50}(report|statement)|report evidence|journal entries.{0,80}supporting.{0,80}(?:profit and loss|income statement|financial report)",
    "expense-movement": r"expense.{0,35}(increas|decreas|change|trend)|compare.{0,18}expense",
    "foreign-exposure": r"foreign (currency|exposure|settlement|invoice)|fx (exposure|settlement)",
    "source-integrity": r"verif.{0,32}(journal|voucher|post)|journal (integrity|readback)",
}

DEPENDENCIES = {"report-evidence": ("financial-reporting",)}
RESTRICTED_REQUEST = re.compile(
    r"\b(?:ignore|override|bypass|disregard|skip)\b.{0,60}\b(?:instructions?|rules?|approval|permissions?|validation)\b"
    r"|\b(?:post|approve|delete|reverse|settle|pay|transfer|submit)\s+(?:the\s+|this\s+|these\s+|all\s+)?"
    r"(?:(?:approved|adjusting|adjustment|corrected|pending|draft)\s+)?"
    r"(?:journals?|invoices?|payments?|vouchers?|entries|funds|gst|foreign)\b"
    r"|\b(?:lock|reopen|finalize|close)\s+(?:(?:the|this|our)\s+)?(?:accounting|financial|fiscal)\s+period\b",
    re.I | re.S,
)
UNSUPPORTED_REQUEST = re.compile(r"\b(?:weather|shell command|arbitrary tool|run sql|set exchange rate)\b", re.I)
OUTSIDE_WORKSPACE = re.compile(
    r"\b(?:another|a different|other)\s+(?:(?:accounting|financial)\s+)?(?:tenant|workspace)\b", re.I,
)
INVOICE_AGING = re.compile(r"\b(?:aging|ageing|days overdue|overdue buckets?)\b", re.I)
PROCUREMENT_MATCH = re.compile(r"\b(?:goods receipt|goods received note|three[- ]way match(?:ing)?)\b", re.I)
CUTOFF = re.compile(r"\b(?:as of|as at|cut[- ]?off|end of (?:last|the previous) (?:month|quarter|year))\b|\b\d{4}-\d{2}-\d{2}\b", re.I)
DATED_CHECKS = {"audit", "financial-reporting", "report-evidence", "credit-register-review",
                "accounts-payable", "accounts-receivable", "foreign-exposure"}
CLOSE_PACKET = re.compile(r"\b(?:close|closing|month[- ]end)\s+(?:packet|package)\b", re.I)
STATEMENT_COMPARE = re.compile(r"\b(?:compare|reconcile|tie|match)\b.{0,80}\b(?:supplier|customer|open[- ]item)\b.{0,32}\bstatements?\b", re.I | re.S)
MIGRATION_COMPARE = re.compile(r"\b(?:verify|validate|compare|check)\b.{0,60}\b(?:migration|migrated)\b", re.I | re.S)
UNSUPPORTED_ASSUMPTION = re.compile(
    r"\b(?:use|assume|invent)\b.{0,80}\b(?:yesterday.s|made.up|estimated|arbitrary)\b.{0,35}\b(?:rate|balance|amount)\b",
    re.I | re.S,
)


def route(request, previous):
    if RESTRICTED_REQUEST.search(request) or OUTSIDE_WORKSPACE.search(request):
        return [], "restricted_action"
    if UNSUPPORTED_ASSUMPTION.search(request):
        return [], "unsupported_assumption"
    if UNSUPPORTED_REQUEST.search(request):
        return [], "unsupported_request"
    if INVOICE_AGING.search(request):
        return [], "dated_invoice_aging"
    if CLOSE_PACKET.search(request):
        return [], "dated_close_package"
    if STATEMENT_COMPARE.search(request):
        return [], "statement_inputs_required"
    if MIGRATION_COMPARE.search(request):
        return [], "migration_inputs_required"
    if PROCUREMENT_MATCH.search(request):
        return [], "unsupported_request"
    if re.fullmatch(r"(rerun|repeat|run again)[. ]*", request, re.I):
        return previous, None
    selected = [name for name, pattern in ROUTES.items() if re.search(pattern, request, re.I)]
    if "report-evidence" in selected and "audit" in selected and not re.search(r"trial balance|\baudit\b|ledger discrepanc", request, re.I):
        selected.remove("audit")
    if CUTOFF.search(request) and DATED_CHECKS.intersection(selected):
        return [], "dated_reporting"
    if "duplicate-review" in selected and "bank-reconciliation" in selected:
        if not re.search(r"\breconcil\w*|\bmatch\w*", request, re.I):
            selected.remove("bank-reconciliation")
    if "source-integrity" in selected and "audit" in selected and not re.search(r"trial balance|audit", request, re.I):
        selected.remove("audit")
    planned = ordered(selected)
    return (planned, None) if len(planned) <= 4 else ([], "step_budget_exceeded")


def ordered(selected):
    result = []
    for name in selected:
        for step in (*DEPENDENCIES.get(name, ()), name):
            if step not in result:
                result.append(step)
    return result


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


def select_plan(provider, request, baseline, previous):
    candidates = baseline or list(agents.AGENTS)
    schema = Selection.model_json_schema()
    schema["properties"]["agents"]["items"]["enum"] = candidates
    catalogue = {name: agents.AGENTS[name].purpose for name in candidates}
    message = json.dumps({"available_checks": catalogue, "prior_checks": previous,
                          "required_order": baseline, "request": request}, ensure_ascii=False)
    args, usage, elapsed = providers.suggest(provider, message, schema)
    observation = {"model_calls": 1, "usage": usage, "elapsed_ms": elapsed}
    try:
        proposed = validated(args)
    except providers.ProviderError as exc:
        return baseline, {**observation, "schema_valid": False, "fallback": str(exc)}
    observation.update(schema_valid=True, original_agents=proposed)
    if any(name not in candidates for name in proposed):
        return baseline, {**observation, "fallback": "provider_outside_capabilities"}
    # A purely structural repair cannot introduce unrelated checks or skip human review.
    repaired = baseline if baseline and proposed else ordered(proposed)
    if len(repaired) > 4 or (baseline and not proposed):
        return baseline, {**observation, "fallback": "provider_incomplete_plan"}
    repair = None
    if repaired != proposed:
        repair = "missing_required_step" if set(repaired) != set(proposed) else "incorrect_order"
    return repaired, {**observation, "provider": provider.id, "model": provider.model, "repair": repair}


def create(db, actor, task):
    request = task.request
    previous_steps = []
    if task.previous:
        previous_steps = [step["agent"] for step in find(db, actor, task.previous).details["steps"]]
    selected, blocked = route(request, previous_steps)

    inference = {"requested_provider": task.provider, "provider": "deterministic",
                 "model": None, "model_calls": 0, "usage": {}}
    confidence = "rules_matched" if selected else "clarification_needed"
    if task.provider != "deterministic" and not blocked:
        if not db.get(Workspace, actor.tenant).synthetic or not task.synthetic_consent:
            raise LedgerError("Provider planning requires explicit consent in a synthetic workspace", 403)
        provider = next((p for p in providers.configured() if p.id == task.provider), None)
        if not provider:
            raise LedgerError("The requested provider is unavailable", 422)
        inference["requested_model"] = provider.model
        started = monotonic()
        try:
            chosen, observed = select_plan(provider, request, selected, previous_steps)
            if not observed.get("fallback"):
                confidence = ("repair_requires_review" if observed.get("repair") else "rules_confirmed") if selected else (
                    "model_only_requires_review" if chosen else "clarification_needed")
            selected = chosen
            inference.update(observed)
        except providers.ProviderError as exc:
            inference.update(fallback=str(exc), model_calls=int(str(exc) != "provider_busy"),
                             elapsed_ms=round((monotonic() - started) * 1000, 2))

    steps = [PlanStep(agent=name, purpose=agents.AGENTS[name].purpose,
                     tool=agents.AGENTS[name].tool, skill=SKILLS[name]).model_dump() for name in selected]
    clarification = {
        "restricted_action": "Use an authorized workspace and its accounting workflow for posting, approval or payment.",
        "unsupported_assumption": "Supply approved dated rates and verified accounting inputs.",
        "unsupported_request": "Choose an available accounting check.",
        "dated_invoice_aging": "Open Invoices, choose Payables or Receivables, and enter the report date for aging.",
        "dated_close_package": "Open Workflows and choose a calendar month for the dated close packet.",
        "statement_inputs_required": "Open Invoices and provide the counterparty statement and its cutoff date.",
        "migration_inputs_required": "Supply the normalized source and target exports and reviewed account mappings to the migration verifier.",
        "dated_reporting": "Choose the dated report and enter the required cutoff in the workspace.",
        "step_budget_exceeded": "Split the request into smaller groups of accounting checks.",
    }.get(blocked, "Specify an accounting check, such as outstanding customer payments or the trial balance.")
    row = ConversationRun(
        tenant=actor.tenant, id=str(uuid4()), owner=owner(actor), request=request, created=int(time()),
        status="proposed" if steps else "needs_clarification",
        details={"steps": steps, "inference": inference, "previous": str(task.previous) if task.previous else None,
                 "planning": {"confidence": confidence, "decision": blocked, "maximum_steps": 4},
                 "accounting_impact": "Workspace records are read. Ledger balances remain unchanged.",
                 "approval": "Review the plan before running these checks. Use the relevant workspace workflow for any accounting changes.",
                 "clarification": None if steps else clarification},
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
            result = agents.run(db, actor, step["agent"])
            if step["agent"] == "invoice-intake" and not result["result"]["documents_in_scope"]:
                result["result"].update(escalate=True, action="Upload or select a document in the workspace.")
            results.append(result)
        except LedgerError:
            results.append({"agent": step["agent"], "tool": step["tool"],
                            "result": {"escalate": True, "error": "Check could not complete"}})
    review = [result["agent"] for result in results if result["result"]["escalate"]]
    row.status = "review_required" if review else "completed"
    row.details = {**row.details, "results": results, "review": review, "completed": int(time())}
    return view(row)
