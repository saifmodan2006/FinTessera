"""Versioned, manually advanced workflows with durable checkpoints."""

from time import time
from typing import Annotated, Literal
from uuid import uuid4

from pydantic import Field, field_validator, model_validator
from sqlalchemy import BigInteger, ForeignKey, ForeignKeyConstraint, Integer, JSON, String, func, select
from sqlalchemy.orm import Mapped, mapped_column

from . import agents, ledger
from .close_packet import ClosePacket, collect
from .models import Base
from .schemas import Input, Proposal


class WorkflowVersion(Base):
    __tablename__ = "workflow_versions"
    tenant: Mapped[str] = mapped_column(ForeignKey("workspaces.id"), primary_key=True)
    slug: Mapped[str] = mapped_column(String(60), primary_key=True)
    version: Mapped[int] = mapped_column(Integer, primary_key=True)
    definition: Mapped[dict] = mapped_column(JSON)


class WorkflowRun(Base):
    __tablename__ = "workflow_runs"
    tenant: Mapped[str] = mapped_column(String(40), primary_key=True)
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    slug: Mapped[str] = mapped_column(String(60))
    version: Mapped[int] = mapped_column(Integer)
    owner: Mapped[str] = mapped_column(String(80))
    status: Mapped[str] = mapped_column(String(20))
    checkpoint: Mapped[int] = mapped_column(Integer)
    results: Mapped[list] = mapped_column(JSON)
    close_window: Mapped[dict | None] = mapped_column(JSON)
    updated: Mapped[int] = mapped_column(BigInteger)
    __table_args__ = (ForeignKeyConstraint(
        ["tenant", "slug", "version"], ["workflow_versions.tenant", "workflow_versions.slug", "workflow_versions.version"]),)


class Report(Input):
    kind: Literal["trial_balance", "bank_review", "invoice_review", "human_review"]


class Simulation(Input):
    kind: Literal["simulate"]
    proposal: Proposal


class Branch(Input):
    kind: Literal["branch"]
    balanced_next: Annotated[int, Field(strict=True, ge=2, le=13)]
    unbalanced_next: Annotated[int, Field(strict=True, ge=2, le=13)]


class AccountingCheck(Input):
    kind: Literal["accounting_check"]
    agent: Annotated[str, Field(min_length=1, max_length=50)]

    @field_validator("agent")
    @classmethod
    def catalogued_check(cls, name):
        if name not in agents.AGENTS:
            raise ValueError("Select a catalogued accounting check")
        return name


Node = Annotated[Report | Simulation | Branch | AccountingCheck | ClosePacket, Field(discriminator="kind")]


class Workflow(Input):
    title: Annotated[str, Field(min_length=1, max_length=100)]
    nodes: Annotated[list[Node], Field(min_length=1, max_length=12)]


    @model_validator(mode="after")
    def branch_targets(self):
        if any(isinstance(node, ClosePacket) for node in self.nodes):
            if [node.kind for node in self.nodes] != ["month_end_packet", "human_review"]:
                raise ValueError("A close packet workflow requires the packet step followed by independent review")
        for position, node in enumerate(self.nodes, 1):
            if node.kind == "branch":
                if not any(step.kind == "trial_balance" for step in self.nodes[:position - 1]):
                    raise ValueError("A branch requires a prior trial-balance step")
                if not all(position < target <= len(self.nodes) + 1 for target in
                           (node.balanced_next, node.unbalanced_next)):
                    raise ValueError("Branch targets must be forward steps or the end of the workflow")
        return self

class SaveWorkflow(Input):
    expected_version: Annotated[int, Field(strict=True, ge=0)]
    definition: Workflow


class WorkflowBundle(Input):
    format: Literal["fintessera.workflow/v1"]
    definition: Workflow
    sha256: Annotated[str, Field(pattern=r"^[0-9a-f]{64}$")]


class ImportWorkflow(Input):
    expected_version: Annotated[int, Field(strict=True, ge=0)]
    bundle: WorkflowBundle


class Step(Input):
    checkpoint: Annotated[int, Field(strict=True, ge=0, le=12)]


TEMPLATES = [
    {"id": "close-review", "title": "Month-end review packet",
     "nodes": [{"kind": "trial_balance"}, {"kind": "bank_review"}, {"kind": "invoice_review"}, {"kind": "human_review"}]},
    {"id": "cash-review", "title": "Cash and bank review",
     "nodes": [{"kind": "bank_review"}, {"kind": "trial_balance"}]},
    {"id": "receivable-review", "title": "Outstanding invoices review",
     "nodes": [{"kind": "invoice_review"}, {"kind": "human_review"}]},
    {"id": "evidence-review", "title": "Posted journal and report evidence review",
     "nodes": [{"kind": "accounting_check", "agent": "source-integrity"},
               {"kind": "accounting_check", "agent": "report-evidence"}, {"kind": "human_review"}]},
]


def save(db, actor, slug, data):
    ledger.require(actor, "preparer")
    revision = ledger.lock_workspace(db, actor.tenant)
    current = db.scalar(select(func.max(WorkflowVersion.version)).where(
        WorkflowVersion.tenant == actor.tenant, WorkflowVersion.slug == slug)) or 0
    if current != data.expected_version:
        raise ledger.LedgerError("The workflow changed. Reload its latest version before saving.", 409)
    version = current + 1
    content = data.definition.model_dump(mode="json")
    db.add(WorkflowVersion(tenant=actor.tenant, slug=slug, version=version, definition=content))
    ledger.audit(db, actor, revision, "workflow_saved", slug, version=version)
    return {"slug": slug, "version": version, **content}


def versions(db, tenant):
    rows = db.scalars(select(WorkflowVersion).where(WorkflowVersion.tenant == tenant)
                      .order_by(WorkflowVersion.slug, WorkflowVersion.version.desc()).limit(100))
    return [{"slug": version.slug, "version": version.version, **version.definition} for version in rows]


def export_definition(db, tenant, slug, version):
    row = db.get(WorkflowVersion, (tenant, slug, version))
    if row is None:
        raise ledger.LedgerError("Workflow version not found", 404)
    content = {"format": "fintessera.workflow/v1", "definition": row.definition}
    return {**content, "sha256": ledger.digest(content)}


def import_definition(db, actor, slug, data):
    ledger.require(actor, "preparer")
    content = data.bundle.model_dump(mode="json", exclude={"sha256"})
    if ledger.digest(content) != data.bundle.sha256:
        raise ledger.LedgerError("Workflow bundle digest does not match", 409)
    return save(db, actor, slug, SaveWorkflow(expected_version=data.expected_version,
                                               definition=data.bundle.definition))

def info(run):
    return {"id": run.id, "slug": run.slug, "version": run.version, "owner": run.owner,
            "status": run.status, "checkpoint": run.checkpoint, "results": run.results, "updated": run.updated,
            **({"close_window": run.close_window} if run.close_window else {})}


def runs(db, tenant):
    return [info(run) for run in db.scalars(select(WorkflowRun).where(WorkflowRun.tenant == tenant)
                                            .order_by(WorkflowRun.updated.desc(), WorkflowRun.id).limit(80))]


def get_run(db, tenant, run_id):
    run = db.get(WorkflowRun, (tenant, run_id))
    if run is None:
        raise ledger.LedgerError("Workflow execution not found", 404)
    return run


def start(db, actor, slug, version, *, close_window=None):
    ledger.require(actor, "preparer")
    revision = ledger.lock_workspace(db, actor.tenant)
    version_row = db.get(WorkflowVersion, (actor.tenant, slug, version))
    if version_row is None:
        raise ledger.LedgerError("Workflow version not found", 404)
    initial = "awaiting_review" if version_row.definition["nodes"][0]["kind"] == "human_review" else "ready"
    run = WorkflowRun(tenant=actor.tenant, id=str(uuid4()), slug=slug, version=version, owner=actor.name,
                      status=initial, checkpoint=0, results=[], updated=int(time()), close_window=close_window)
    db.add(run)
    ledger.audit(db, actor, revision, "workflow_started", run.id, slug=slug, version=version)
    return info(run)


def advance(db, actor, run_id, checkpoint):
    revision = ledger.lock_workspace(db, actor.tenant)
    run = get_run(db, actor.tenant, run_id)
    if run.checkpoint != checkpoint or run.status not in ("ready", "awaiting_review"):
        raise ledger.LedgerError("This workflow checkpoint is no longer current", 409)
    definition = db.get(WorkflowVersion, (actor.tenant, run.slug, run.version)).definition
    nodes = Workflow.model_validate(definition).nodes
    node = nodes[checkpoint]
    next_step = checkpoint + 1
    if node.kind == "human_review":
        ledger.require(actor, "approver")
        if actor.name == run.owner:
            raise ledger.LedgerError("A separate reviewer must confirm this checkpoint", 403)
        result = {"reviewed_by": actor.name}
        if isinstance(nodes[0], ClosePacket):
            package = close_package(db, actor.tenant, run)
            if package["status"] == "outdated":
                raise ledger.LedgerError("The close packet is outdated. Start a fresh workflow to review this period", 409)
            result["snapshot_sha256"] = package["packet"]["snapshot_sha256"]
    else:
        ledger.require(actor, "preparer")
        if actor.name != run.owner:
            raise ledger.LedgerError("Only the workflow starter can advance this checkpoint", 403)
        if isinstance(node, Branch):
            prior = next((item["result"]["balanced"] for item in reversed(run.results)
                          if item["kind"] == "trial_balance"), None)
            if prior is None:
                raise ledger.LedgerError("No trial-balance result is available for this branch", 409)
            target = node.balanced_next if prior else node.unbalanced_next
            next_step = target - 1
            result = {"balanced": prior, "next_step": target}
        else:
            if isinstance(node, ClosePacket) and run.close_window:
                result = collect(db, actor.tenant, dated_node(node, run.close_window), require_open=False)
            else:
                result = evaluate(db, actor.tenant, node)
    run.results = [*run.results, {"checkpoint": checkpoint, "kind": node.kind, "actor": actor.name, "result": result}]
    run.checkpoint = next_step
    if run.checkpoint == len(nodes):
        run.status = "completed"
    else:
        run.status = "awaiting_review" if nodes[run.checkpoint].kind == "human_review" else "ready"
    run.updated = int(time())
    ledger.audit(db, actor, revision, "workflow_checkpoint", run.id, checkpoint=checkpoint, kind=node.kind)
    return info(run)


def evaluate(db, tenant, node):
    from .subledger import invoice_balances

    if isinstance(node, Simulation):
        return ledger.simulate(db, tenant, node.proposal)
    if isinstance(node, AccountingCheck):
        return agents.run_for_workspace(db, tenant, node.agent)
    if isinstance(node, ClosePacket):
        return collect(db, tenant, node)
    if node.kind == "trial_balance":
        return agents.review_trial_balance(db, tenant)
    if node.kind == "bank_review":
        return agents.review_cash(db, tenant)
    invoices = invoice_balances(db, tenant)
    return {"scope_limit": 200, "outstanding": [row for row in invoices if row["remaining"]]}


def close_package(db, tenant, run):
    prepared = next((item["result"] for item in run.results if item["kind"] == "month_end_packet"), None)
    if prepared is None:
        raise ledger.LedgerError("Close package not found for this execution", 404)
    version = db.get(WorkflowVersion, (tenant, run.slug, run.version))
    node = ClosePacket.model_validate(version.definition["nodes"][0])
    if run.close_window:
        node = dated_node(node, run.close_window)
    observed = collect(db, tenant, node, require_open=False)["snapshot_sha256"]
    review = next((item["result"] for item in run.results if item["kind"] == "human_review"), None)
    return {"workflow_run": run.id, "status": run.status if prepared["snapshot_sha256"] == observed else "outdated",
            "current_snapshot_sha256": observed, "packet": prepared, "review": review}


def dated_node(node, window):
    return ClosePacket.model_validate({
        **node.model_dump(mode="json"), "period_start": window["period_start"], "period_end": window["period_end"],
        "reporting_range": True,
    })


def prepare_close_adjustment(db, actor, run_id, reference):
    ledger.require(actor, "preparer")
    ledger.lock_workspace(db, actor.tenant)
    run = get_run(db, actor.tenant, run_id)
    if run.owner != actor.name and run.status != "completed":
        raise ledger.LedgerError("Only the workflow preparer can draft an adjustment before sign-off", 403)
    package = close_package(db, actor.tenant, run)
    if package["status"] not in ("awaiting_review", "completed"):
        raise ledger.LedgerError("Prepare adjustments from a current close packet", 409)
    packet = package["packet"]
    row = next((item for item in packet.get("supporting_checks", {}).get("adjustments", [])
                if item["reference"].casefold() == reference.casefold()), None)
    if row is None:
        raise ledger.LedgerError("This close packet has no such adjustment", 404)
    if row["problem"] or not row["simulation"]:
        raise ledger.LedgerError("Resolve the adjustment validation finding first", 409)
    proposal = Proposal.model_validate(row["proposal"])
    source = "close-adjustment:" + ledger.digest([packet["period_start"], reference.casefold()])
    return ledger.prepare(db, actor, source, proposal, {
        "kind": "close_adjustment", "workflow_run": run_id, "period_end": packet["period_end"],
        "reference": row["reference"], "explanation": row["explanation"], "close_snapshot_sha256": packet["snapshot_sha256"],
    })


def cancel(db, actor, run_id):
    ledger.require(actor, "preparer")
    revision = ledger.lock_workspace(db, actor.tenant)
    run = get_run(db, actor.tenant, run_id)
    if actor.name != run.owner or run.status not in ("ready", "awaiting_review"):
        raise ledger.LedgerError("This workflow cannot be cancelled by this identity", 409)
    run.status = "cancelled"
    run.updated = int(time())
    ledger.audit(db, actor, revision, "workflow_cancelled", run.id)
    return info(run)
