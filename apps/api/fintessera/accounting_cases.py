"""Company-scoped accounting exception assignment and independent resolution."""

from datetime import date
from time import time
from typing import Annotated, Literal
from uuid import UUID, uuid4

from pydantic import Field, model_validator
from sqlalchemy import BigInteger, CheckConstraint, Date, ForeignKey, Index, Integer, JSON, String, UniqueConstraint, or_, select
from sqlalchemy.orm import Mapped, mapped_column

from . import access, fixed_assets, intake, inventory, ledger, workflows
from .models import BankRow, Base, Event, Identity, Journal, Run
from .schemas import Input, LIMIT, PostingDate, Reference

Category = Literal["missing_document", "duplicate_invoice", "bank", "unallocated_payment", "advance_credit",
                   "supplier_statement", "customer_statement", "purchase_matching", "cash_classification",
                   "asset_depreciation", "inventory", "foreign_currency", "failed_workflow", "invalid_approval"]
Severity = Literal["low", "medium", "high", "critical"]
State = Literal["open", "assigned", "awaiting_review", "resolved"]
Name = Annotated[str, Field(min_length=1, max_length=80)]
Note = Annotated[str, Field(min_length=1, max_length=800)]
Money = Annotated[int, Field(strict=True, ge=-LIMIT, le=LIMIT)]
SourceKind = Literal["document", "bank", "journal", "run", "workflow", "asset", "inventory"]
SOURCE_MODELS = {"document": intake.DocumentReview, "bank": BankRow, "journal": Journal, "run": Run,
                 "workflow": workflows.WorkflowRun, "asset": fixed_assets.Asset, "inventory": inventory.Product}


class Case(Base):
    __tablename__ = "accounting_cases"
    tenant: Mapped[str] = mapped_column(ForeignKey("workspaces.id"), primary_key=True)
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    source_key: Mapped[str] = mapped_column(String(64))
    category: Mapped[str] = mapped_column(String(40))
    title: Mapped[str] = mapped_column(String(120))
    severity: Mapped[str] = mapped_column(String(12))
    state: Mapped[str] = mapped_column(String(18))
    assignee: Mapped[str | None] = mapped_column(String(80))
    reviewer: Mapped[str | None] = mapped_column(String(80))
    due: Mapped[date | None] = mapped_column(Date)
    version: Mapped[int] = mapped_column(Integer)
    updated: Mapped[int] = mapped_column(BigInteger)
    evidence: Mapped[dict] = mapped_column(JSON)
    __table_args__ = (UniqueConstraint("tenant", "source_key"),
                      CheckConstraint("state in ('open','assigned','awaiting_review','resolved')"),
                      Index("ix_accounting_cases_queue", "tenant", "state", "due"))


class Source(Input):
    kind: SourceKind
    reference: Reference


class Finding(Input):
    category: Category
    severity: Severity
    title: Annotated[str, Field(min_length=1, max_length=120)]
    period_start: PostingDate
    period_end: PostingDate
    impact_minor: Money | None = None
    sources: Annotated[list[Source], Field(min_length=1, max_length=12)]
    notes: Note

    @model_validator(mode="after")
    def validate_finding(self):
        if self.period_start > self.period_end or (self.period_end - self.period_start).days > 365:
            raise ValueError("Use a dated accounting window of up to 366 days")
        if len({(row.kind, row.reference) for row in self.sources}) != len(self.sources):
            raise ValueError("List unique case evidence")
        return self


class Version(Input):
    version: Annotated[int, Field(strict=True, ge=1)]


class CaseVersion(Version):
    id: UUID


class Assignment(Input):
    cases: Annotated[list[CaseVersion], Field(min_length=1, max_length=25)]
    assignee: Name
    reviewer: Name
    due: PostingDate


class Submit(Version):
    notes: Note
    documents: Annotated[list[UUID], Field(max_length=12)] = Field(default_factory=list)
    correction_run: UUID | None = None


class Decision(Version):
    notes: Note


def describe(row, tenant):
    return {"id": row.id, "company_id": tenant, "title": row.title, "category": row.category, "severity": row.severity,
            "state": row.state, "assignee": row.assignee, "reviewer": row.reviewer, "version": row.version,
            "due": row.due.isoformat() if row.due else None, "updated": row.updated, **row.evidence}


def get(db, tenant, identifier):
    row = db.get(Case, (tenant, identifier))
    if row is None:
        raise ledger.LedgerError("Accounting exception not found", 404)
    return row


def detail(db, tenant, identifier):
    row = get(db, tenant, identifier)
    history = db.scalars(select(Event).where(Event.tenant == tenant, Event.subject == identifier,
                         Event.action.startswith("accounting_case_")).order_by(Event.revision.desc()).limit(200))
    correction = row.evidence.get("correction_run")
    run = db.get(Run, (tenant, correction)) if correction else None
    return {**describe(row, tenant), "correction_status": run.status if run else None,
            "history": [{"action": event.action, "actor": event.actor, "occurred": event.occurred, **event.detail}
                        for event in history]}


def queue(db, tenant, state=None, severity=None, category=None, q=None):
    query = select(Case).where(Case.tenant == tenant)
    for column, value in [(Case.state, state), (Case.severity, severity), (Case.category, category)]:
        if value:
            query = query.where(column == value)
    if q:
        query = query.where(or_(Case.title.icontains(q, autoescape=True), Case.assignee.icontains(q, autoescape=True)))
    return [describe(row, tenant) for row in db.scalars(query.order_by(Case.updated.desc(), Case.id).limit(100))]


def create(db, actor, data):
    ledger.require(actor, "preparer")
    revision = ledger.lock_workspace(db, actor.tenant)
    for source in data.sources:
        if db.get(SOURCE_MODELS[source.kind], (actor.tenant, source.reference)) is None:
            raise ledger.LedgerError("Select existing source evidence from this company", 404)
    evidence = data.model_dump(mode="json", exclude={"title", "category", "severity"})
    source_key = ledger.digest([data.category, evidence["period_start"], evidence["period_end"],
                                sorted((item.kind, item.reference) for item in data.sources)])
    if db.scalar(select(Case.id).where(Case.tenant == actor.tenant, Case.source_key == source_key)):
        raise ledger.LedgerError("This accounting exception already exists for the selected evidence and period", 409)
    row = Case(tenant=actor.tenant, id=str(uuid4()), title=data.title, category=data.category, severity=data.severity,
               state="open", source_key=source_key, version=1, updated=int(time()), evidence=evidence)
    db.add(row)
    ledger.audit(db, actor, revision, "accounting_case_created", row.id, category=data.category, severity=data.severity)
    return describe(row, actor.tenant)


def can_assign(db, tenant, name, role):
    member = db.get(access.Member, (tenant, name))
    if member is not None:
        return member.enabled and access.ROLE_MAP[member.role] == role
    return db.scalar(select(Identity.name).where(Identity.tenant == tenant, Identity.name == name, Identity.role == role)) is not None


def check_version(row, version, states):
    if row.version != version or row.state not in states:
        raise ledger.LedgerError("Case has changed. Reload the current assignment and review status.", 409)


def transition(db, actor, revision, row, state, action, **details):
    row.state, row.version, row.updated = state, row.version + 1, int(time())
    ledger.audit(db, actor, revision, f"accounting_case_{action}", row.id, state=state, version=row.version, **details)
    return describe(row, actor.tenant)


def assign(db, actor, data):
    ledger.require(actor, "preparer")
    ledger.lock_workspace(db, actor.tenant)
    if (data.assignee == data.reviewer or not can_assign(db, actor.tenant, data.assignee, "preparer")
            or not can_assign(db, actor.tenant, data.reviewer, "approver")):
        raise ledger.LedgerError("Choose separate enabled company accountant and approver identities", 422)
    if len({item.id for item in data.cases}) != len(data.cases):
        raise ledger.LedgerError("Each case can be assigned only once in a batch")
    rows = []
    for item in data.cases:
        row = get(db, actor.tenant, str(item.id))
        check_version(row, item.version, ("open", "assigned"))
        row.assignee, row.reviewer, row.due = data.assignee, data.reviewer, data.due
        revision = ledger.lock_workspace(db, actor.tenant)
        rows.append(transition(db, actor, revision, row, "assigned", "assigned",
                              assignee=row.assignee, reviewer=row.reviewer, due=row.due.isoformat()))
    return rows


def submit(db, actor, identifier, data):
    ledger.require(actor, "preparer")
    revision = ledger.lock_workspace(db, actor.tenant)
    row = get(db, actor.tenant, identifier)
    check_version(row, data.version, ("assigned",))
    if row.assignee != actor.name or row.reviewer == actor.name:
        raise ledger.LedgerError("The assigned accountant must submit this case", 403)
    documents = sorted({str(item) for item in data.documents})
    if any(db.get(intake.DocumentReview, (actor.tenant, identifier)) is None for identifier in documents):
        raise ledger.LedgerError("Select supporting documents from this company", 404)
    correction = str(data.correction_run) if data.correction_run else None
    if correction:
        run = ledger.get_run(db, actor.tenant, correction)
        if run.prepared_by != actor.name or run.status in ("cancelled", "failed"):
            raise ledger.LedgerError("Use an active proposed correction prepared by the assigned accountant", 409)
    row.evidence = {**row.evidence, "submitted_notes": data.notes, "supporting_documents": documents, "correction_run": correction}
    return transition(db, actor, revision, row, "awaiting_review", "submitted",
                      notes=data.notes, supporting_documents=documents, correction_run=correction)


def decide(db, actor, identifier, data, *, reopen):
    revision = ledger.lock_workspace(db, actor.tenant)
    row = get(db, actor.tenant, identifier)
    check_version(row, data.version, ("resolved",) if reopen else ("awaiting_review",))
    reviewer = actor.role == "approver" and actor.name == row.reviewer
    assignee_reopening = reopen and actor.role == "preparer" and actor.name == row.assignee
    if not (reviewer or assignee_reopening) or (not reopen and actor.name == row.assignee):
        raise ledger.LedgerError("An assigned participant with the required review role must make this change", 403)
    if reopen:
        row.evidence = {**row.evidence, "resolution_notes": None, "submitted_notes": None,
                        "supporting_documents": [], "correction_run": None}
        return transition(db, actor, revision, row, "assigned", "reopened", notes=data.notes)
    row.evidence = {**row.evidence, "resolution_notes": data.notes}
    return transition(db, actor, revision, row, "resolved", "resolved", notes=data.notes)


def capture_close(db, actor, workflow_id):
    ledger.require(actor, "preparer")
    ledger.lock_workspace(db, actor.tenant)
    run = workflows.get_run(db, actor.tenant, workflow_id)
    package = workflows.close_package(db, actor.tenant, run)
    if package["status"] not in ("awaiting_review", "completed"):
        raise ledger.LedgerError("Use a current close package to prepare cases", 409)
    packet = package["packet"]
    counts = packet["exceptions"]
    start, end = packet["period_start"], packet["period_end"]
    source = Source(kind="workflow", reference=workflow_id)
    cases = []
    for category, title, count in (
        ("missing_document", "Review missing or unprocessed close evidence",
         counts.get("pending_documents", 0) + counts.get("missing_expected_invoices", 0)),
        ("duplicate_invoice", "Review possible duplicate documents", counts.get("possible_duplicate_document_groups", 0)),
        ("bank", "Review unreconciled bank lines", counts.get("unmatched_bank_rows", 0)),
        ("advance_credit", "Review unallocated advances or credits", counts.get("unapplied_credits", 0)),
        ("purchase_matching", "Review purchase matching discrepancies", counts.get("purchase_discrepancies", 0)),
        ("foreign_currency", "Review open foreign-currency invoices", counts.get("open_foreign_invoices", 0)),
        ("invalid_approval", "Review journals with mismatched posting evidence", counts.get("unverified_journals", 0)),
        ("asset_depreciation", "Review fixed asset balances and unposted depreciation", counts.get("asset_review", 0)),
        ("inventory", "Review inventory control differences", counts.get("inventory_differences", 0)),
        ("cash_classification", "Review unclassified cash movements", counts.get("cash_classification", 0)),
        *((category, title, sum(1 for row in packet.get("supporting_checks", {}).get("statements", [])
                                 if row["direction"] == side and row["needs_review"]))
          for category, title, side in (
            ("supplier_statement", "Review supplier statement discrepancies", "purchase"),
            ("customer_statement", "Review customer statement discrepancies", "sale"),
          )),
    ):
        if not count:
            continue
        key = ledger.digest([category, start, end, [(source.kind, source.reference)]])
        existing = db.scalar(select(Case).where(Case.tenant == actor.tenant, Case.source_key == key))
        if existing:
            cases.append(describe(existing, actor.tenant))
        else:
            cases.append(create(db, actor, Finding(
                category=category, severity="high" if category == "invalid_approval" else "medium", title=title,
                period_start=start, period_end=end, sources=[source],
                notes=f"{count} findings in close snapshot {packet['snapshot_sha256']}. Review the package evidence.",
            )))
    return cases
