"""Posted invoice balances and approved INR payment allocations."""

from datetime import date
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, Field
from sqlalchemy import BigInteger, CheckConstraint, ForeignKeyConstraint, Index, String, and_, func, select
from sqlalchemy.orm import Mapped, aliased, mapped_column

from . import ledger
from .models import Base, Journal, Run
from .schemas import Input, LIMIT, PostingDate, Proposal, Reference, to_minor


class Allocation(Base):
    __tablename__ = "payment_allocations"
    tenant: Mapped[str] = mapped_column(String(40), primary_key=True)
    payment_run: Mapped[str] = mapped_column(String(36), primary_key=True)
    invoice_run: Mapped[str] = mapped_column(String(36))
    amount: Mapped[int] = mapped_column(BigInteger)
    __table_args__ = (
        ForeignKeyConstraint(["tenant", "payment_run"], ["runs.tenant", "runs.id"]),
        ForeignKeyConstraint(["tenant", "invoice_run"], ["runs.tenant", "runs.id"]),
        CheckConstraint("amount > 0"),
        Index("ix_allocation_invoice", "tenant", "invoice_run"),
    )


class Payment(Input):
    invoice_id: UUID
    reference: Reference
    booked: PostingDate
    amount: Annotated[int, Field(strict=True, gt=0, le=LIMIT)]


InvoiceDirection = Literal["purchase", "sale"]


class AgingTotals(BaseModel):
    outstanding_minor: int = 0
    invoice_count: int = 0
    unknown_due: int = 0
    current: int = 0
    overdue_1_30: int = 0
    overdue_31_60: int = 0
    overdue_61_90: int = 0
    overdue_91_plus: int = 0


class AgingParty(AgingTotals):
    party: str


class AgingReport(AgingTotals):
    as_of: date
    direction: InvoiceDirection
    currency: Literal["INR"] = "INR"
    parties: list[AgingParty] = Field(default_factory=list)


def active_journals(tenant, through):
    reversal = aliased(Journal)
    return (select(Journal).where(Journal.tenant == tenant, Journal.booked <= through,
            Journal.reversal_of.is_(None),
            ~select(reversal.id).where(reversal.tenant == tenant, reversal.reversal_of == Journal.id,
                                       reversal.booked <= through).exists())).subquery()


def applied(db, tenant, invoice_run, through):
    payment = active_journals(tenant, through)
    amount = db.scalar(select(func.coalesce(func.sum(Allocation.amount), 0))
        .join(payment, and_(payment.c.tenant == Allocation.tenant, payment.c.run_id == Allocation.payment_run))
        .where(Allocation.tenant == tenant, Allocation.invoice_run == invoice_run))
    return int(amount)


def invoice_state(db, tenant, run_id, through):
    posted = active_journals(tenant, through)
    match = db.execute(select(Run, posted.c.id, posted.c.booked)
                       .join(posted, and_(Run.tenant == posted.c.tenant, Run.id == posted.c.run_id))
                       .where(Run.tenant == tenant, Run.id == run_id)).one_or_none()
    if match is None or match[0].evidence.get("kind") != "invoice":
        raise ledger.LedgerError("Outstanding invoice not found", 404)
    run, journal_id, booked = match
    return invoice_summary(run, journal_id, booked, applied(db, tenant, run_id, through))


def invoice_summary(run, journal_id, booked, paid):
    fields = run.evidence["fields"]
    total = to_minor(fields["total"])
    return {"id": run.id, "journal_id": journal_id, "direction": fields["direction"], "number": fields["number"],
            "party": fields["party"], "booked": booked.isoformat(), "total": total, "paid": paid,
            "remaining": total - paid, "currency": fields["currency"],
            **({"due": fields["due"]} if fields.get("due") is not None else {}),
            **({"fx": run.evidence["fx"]} if "fx" in run.evidence else {})}


def invoice_balances(db, tenant, through=None):
    query = invoice_rows(tenant, through or date.max)
    rows = db.execute(query.limit(200))
    return [invoice_summary(run, jid, booked, int(paid)) for run, jid, booked, paid in rows]


def invoice_rows(tenant, through):
    posted = active_journals(tenant, through)
    payments = (select(Allocation.invoice_run, func.sum(Allocation.amount).label("paid"))
                .join(posted, and_(Allocation.tenant == posted.c.tenant, Allocation.payment_run == posted.c.run_id))
                .where(Allocation.tenant == tenant).group_by(Allocation.invoice_run)).subquery()
    return (select(Run, posted.c.id, posted.c.booked, func.coalesce(payments.c.paid, 0))
            .join(posted, and_(Run.tenant == posted.c.tenant, Run.id == posted.c.run_id))
            .outerjoin(payments, payments.c.invoice_run == Run.id)
            .where(Run.tenant == tenant, Run.evidence["kind"].as_string() == "invoice")
            .order_by(posted.c.booked.desc(), Run.id))


def aging(db, tenant, direction: InvoiceDirection, as_of: date) -> AgingReport:
    report = AgingReport(direction=direction, as_of=as_of)
    parties: dict[str, AgingParty] = {}
    query = invoice_rows(tenant, as_of).where(Run.evidence["fields"]["direction"].as_string() == direction)
    for run, journal_id, booked, paid in db.execute(query.execution_options(yield_per=200)):
        invoice = invoice_summary(run, journal_id, booked, int(paid))
        amount = invoice["remaining"]
        if amount <= 0:
            continue
        party_key = invoice["party"].casefold()
        if party_key not in parties:
            parties[party_key] = AgingParty(party=invoice["party"])
        bucket = "unknown_due"
        if "due" in invoice:
            days_overdue = (as_of - date.fromisoformat(invoice["due"])).days
            bucket = next((name for limit, name in ((0, "current"), (30, "overdue_1_30"),
                          (60, "overdue_31_60"), (90, "overdue_61_90")) if days_overdue <= limit),
                          "overdue_91_plus")
        for totals in (report, parties[party_key]):
            totals.outstanding_minor += amount
            totals.invoice_count += 1
            setattr(totals, bucket, getattr(totals, bucket) + amount)
    report.parties = sorted(parties.values(), key=lambda party: (-party.outstanding_minor, party.party.casefold()))
    return report


def latest_activity(db, tenant, invoice_run):
    payment = aliased(Journal)
    reversal = aliased(Journal)
    dates = db.execute(select(payment.booked, reversal.booked)
        .select_from(Allocation)
        .join(payment, and_(payment.tenant == Allocation.tenant, payment.run_id == Allocation.payment_run))
        .outerjoin(reversal, and_(reversal.tenant == Allocation.tenant, reversal.reversal_of == payment.id))
        .where(Allocation.tenant == tenant, Allocation.invoice_run == invoice_run))
    return max((value for row in dates for value in row if value), default=date.min)


def verify_payment(db, tenant, invoice_id, amount, booked):
    # Use all currently posted allocations, even when preparing a backdated payment.
    invoice = invoice_state(db, tenant, invoice_id, date.max)
    if booked < date.fromisoformat(invoice["booked"]):
        raise ledger.LedgerError("A payment cannot precede its invoice", 409)
    if booked < latest_activity(db, tenant, invoice_id):
        raise ledger.LedgerError("A payment cannot precede another allocation or reversal for this invoice", 409)
    if amount > invoice["remaining"]:
        raise ledger.LedgerError("Payment exceeds the outstanding invoice balance", 409)
    return invoice


def active_allocations(db, tenant, invoice_id):
    posted = active_journals(tenant, date.max)
    return db.scalars(
        select(Run).join(posted, and_(Run.tenant == posted.c.tenant, Run.id == posted.c.run_id))
        .join(Allocation, and_(Run.tenant == Allocation.tenant, Run.id == Allocation.payment_run))
        .where(Allocation.tenant == tenant, Allocation.invoice_run == invoice_id)
    )


def verify_base_payment(db, tenant, invoice_id, amount, booked):
    invoice = verify_payment(db, tenant, invoice_id, amount, booked)
    if "fx" in invoice and any(run.evidence["kind"] == "fx_payment"
                               for run in active_allocations(db, tenant, invoice_id)):
        raise ledger.LedgerError("Use foreign settlement for this invoice", 409)
    return invoice


def draft_payment(db, actor, data: Payment):
    ledger.require(actor, "preparer")
    ledger.lock_workspace(db, actor.tenant)
    invoice_id = str(data.invoice_id)
    invoice = verify_base_payment(db, actor.tenant, invoice_id, data.amount, data.booked)
    purchase = invoice["direction"] == "purchase"
    debit, credit = ("2000", "1000") if purchase else ("1000", "1100")
    proposal = Proposal(booked=data.booked, memo=f"Payment for {invoice['number']}",
                        lines=[{"account": debit, "debit": data.amount}, {"account": credit, "credit": data.amount}])
    run = ledger.prepare(db, actor, f"payment:{data.reference.casefold()}", proposal,
                         {"kind": "payment", "invoice_id": invoice_id, "amount": data.amount,
                          "reference": data.reference})
    db.flush()
    db.add(Allocation(tenant=actor.tenant, payment_run=run.id, invoice_run=invoice_id, amount=data.amount))
    return run


def validate_posting(db, run, proposal):
    kind = run.evidence.get("kind")
    if kind in ("payment", "fx_payment", "credit_application"):
        link = db.get(Allocation, (run.tenant, run.id))
        if (link is None or link.invoice_run != run.evidence["invoice_id"]
                or link.amount != run.evidence["amount"]):
            raise ledger.LedgerError("Payment allocation evidence does not match", 409)
        if kind == "fx_payment":
            from .fx import validate_settlement

            validate_settlement(db, run, proposal)
        elif kind == "payment":
            verify_base_payment(db, run.tenant, link.invoice_run, link.amount, proposal.booked)
    if run.reversal_of:
        original = db.get(Journal, (run.tenant, run.reversal_of))
        if original and (applied(db, run.tenant, original.run_id, date.max)
                         or proposal.booked < latest_activity(db, run.tenant, original.run_id)):
            raise ledger.LedgerError("Reverse the allocations first and preserve their dates when reversing an invoice", 409)
        if original:
            link = db.get(Allocation, (run.tenant, original.run_id))
            if link:
                invoice = db.scalar(select(Journal).where(Journal.tenant == run.tenant,
                                                         Journal.run_id == link.invoice_run))
                if invoice and proposal.booked < invoice.booked:
                    raise ledger.LedgerError("Payment reversal cannot precede the invoice", 409)
                if proposal.booked < latest_activity(db, run.tenant, link.invoice_run):
                    raise ledger.LedgerError("A reversal cannot precede a later payment allocation", 409)
