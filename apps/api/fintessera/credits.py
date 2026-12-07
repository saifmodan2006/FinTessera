"""Approval-controlled INR advances, credit notes, applications and refunds."""

from datetime import date
from typing import Annotated, Literal
from uuid import UUID

from pydantic import Field
from sqlalchemy import and_, select
from sqlalchemy.orm import aliased

from . import ledger, subledger
from .models import Account, Journal, Run
from .schemas import Input, LIMIT, PostingDate, Proposal, Reference


PositiveMinor = Annotated[int, Field(strict=True, gt=0, le=LIMIT)]
CreditKind = Literal["advance", "credit_note"]
CONTROL = {
    "purchase": ("1200", "Supplier advances and credits", "asset"),
    "sale": ("2100", "Customer advances and credits", "liability"),
}
RESERVED = {item[0] for item in CONTROL.values()}
CREDIT_USES = ("credit_application", "advance_refund")


class Advance(Input):
    direction: subledger.InvoiceDirection
    party: Reference
    reference: Reference
    booked: PostingDate
    amount: PositiveMinor


class CreditNote(Input):
    invoice_id: UUID
    reference: Reference
    booked: PostingDate
    amount: PositiveMinor


class CreditUse(Input):
    reference: Reference
    booked: PostingDate
    amount: PositiveMinor


class Application(CreditUse):
    invoice_id: UUID


class CreditBalance(Input):
    id: str
    journal_id: str
    credit_kind: CreditKind
    direction: subledger.InvoiceDirection
    reference: str
    party: str
    booked: date
    currency: Literal["INR"] = "INR"
    amount: int
    consumed_minor: int
    remaining_minor: int
    original_invoice_id: str | None = None


def credit_rows(tenant, through):
    active = subledger.active_journals(tenant, through)
    return (select(Run, active.c.id, active.c.booked)
            .join(active, and_(Run.tenant == active.c.tenant, Run.id == active.c.run_id))
            .where(Run.tenant == tenant, Run.evidence["kind"].as_string() == "credit_source")
            .order_by(active.c.booked.desc(), Run.id))


def usages(db, tenant, through, credit_id=None):
    active = subledger.active_journals(tenant, through)
    query = select(Run).join(active, and_(Run.tenant == active.c.tenant, Run.id == active.c.run_id)).where(
        Run.tenant == tenant, Run.evidence["kind"].as_string().in_(CREDIT_USES))
    if credit_id is not None:
        query = query.where(Run.evidence["credit_id"].as_string() == credit_id)
    result = {}
    for row in db.scalars(query):
        key = row.evidence["credit_id"]
        result[key] = result.get(key, 0) + row.evidence["amount"]
    return result


def balance(run, journal_id, booked, consumed):
    fields = run.evidence
    return CreditBalance(id=run.id, journal_id=journal_id, booked=booked, consumed_minor=consumed,
                         remaining_minor=fields["amount"] - consumed, credit_kind=fields["credit_kind"],
                         direction=fields["direction"], reference=fields["reference"], party=fields["party"],
                         amount=fields["amount"], original_invoice_id=fields.get("original_invoice_id"))


def balances(db, tenant, through, direction=None):
    used = usages(db, tenant, through)
    query = credit_rows(tenant, through)
    if direction:
        query = query.where(Run.evidence["direction"].as_string() == direction)
    return [balance(run, journal_id, booked, used.get(run.id, 0))
            for run, journal_id, booked in db.execute(query)]


def latest_use(db, tenant, credit_id):
    reversal = aliased(Journal)
    dates = db.execute(select(Journal.booked, reversal.booked).join(
        Run, and_(Run.tenant == Journal.tenant, Run.id == Journal.run_id)).outerjoin(
        reversal, and_(reversal.tenant == Journal.tenant, reversal.reversal_of == Journal.id)).where(
        Journal.tenant == tenant, Run.evidence["kind"].as_string().in_(CREDIT_USES),
        Run.evidence["credit_id"].as_string() == credit_id))
    return max((day for row in dates for day in row if day is not None), default=date.min)


def current_credit(db, tenant, credit_id, booked, amount):
    row = db.execute(credit_rows(tenant, date.max).where(Run.id == credit_id)).one_or_none()
    if row is None:
        raise ledger.LedgerError("Posted advance or credit note not found", 404)
    item = balance(*row, usages(db, tenant, date.max, credit_id).get(credit_id, 0))
    if booked < max(item.booked, latest_use(db, tenant, credit_id)):
        raise ledger.LedgerError("Credit use cannot precede the source or its allocation activity", 409)
    if amount > item.remaining_minor:
        raise ledger.LedgerError("Credit use exceeds the available balance", 409)
    return item


def entry(booked, label, debit, credit, amount):
    return Proposal(booked=booked, memo=label, lines=[
        {"account": debit, "debit": amount}, {"account": credit, "credit": amount}])


def note_invoice(db, tenant, invoice_id, booked, amount):
    invoice = subledger.invoice_state(db, tenant, invoice_id, date.max)
    if "fx" in invoice or booked < date.fromisoformat(invoice["booked"]):
        raise ledger.LedgerError("Use an INR invoice and a date on or after its posting", 409)
    notes = db.scalars(credit_rows(tenant, date.max).where(
        Run.evidence["original_invoice_id"].as_string() == invoice_id))
    if amount + sum(note.evidence["amount"] for note in notes) > invoice["total"]:
        raise ledger.LedgerError("Credit notes exceed the original invoice amount", 409)
    return invoice


def draft_source(db, actor, data: Advance | CreditNote):
    ledger.require(actor, "preparer")
    ledger.lock_workspace(db, actor.tenant)
    evidence = {"kind": "credit_source", "reference": data.reference, "amount": data.amount}
    if isinstance(data, CreditNote):
        invoice_id = str(data.invoice_id)
        invoice = note_invoice(db, actor.tenant, invoice_id, data.booked, data.amount)
        direction, party = invoice["direction"], invoice["party"]
        evidence.update(credit_kind="credit_note", original_invoice_id=invoice_id)
        other = "5000" if direction == "purchase" else "4000"
    else:
        direction, party = data.direction, data.party
        evidence.update(credit_kind="advance")
        other = "1000"
    evidence.update(party=party, direction=direction)
    code, name, classification = CONTROL[direction]
    account = db.get(Account, (actor.tenant, code))
    if not account:
        db.add(Account(tenant=actor.tenant, code=code, name=name, kind=classification))
        db.flush()
    elif (account.name, account.kind) != (name, classification):
        raise ledger.LedgerError("The designated credit account is already in use", 409)
    debit, credit = (code, other) if direction == "purchase" else (other, code)
    label = "Credit note" if isinstance(data, CreditNote) else "Advance"
    proposal = entry(data.booked, f"{label} {data.reference}", debit, credit, data.amount)
    source = ledger.digest([direction, party.casefold(), data.reference.casefold(), evidence["credit_kind"]])
    return ledger.prepare(db, actor, f"credit-source:{source}", proposal, evidence)


def use_proposal(db, tenant, credit_id, booked, amount, reference, invoice_id=None):
    credit = current_credit(db, tenant, credit_id, booked, amount)
    if invoice_id is not None:
        invoice = subledger.verify_payment(db, tenant, invoice_id, amount, booked)
        if ("fx" in invoice or credit.direction != invoice["direction"] or credit.party.casefold() != invoice["party"].casefold()
                or (credit.original_invoice_id and credit.original_invoice_id != invoice_id)):
            raise ledger.LedgerError("Credit application requires the matching INR counterparty and eligible invoice", 409)
        other = "2000" if credit.direction == "purchase" else "1100"
        label = "Credit application"
    else:
        if credit.credit_kind != "advance":
            raise ledger.LedgerError("Only the unused portion of an advance can be refunded here", 409)
        other = "1000"
        label = "Advance refund"
    control = CONTROL[credit.direction][0]
    debit, credit_code = (other, control) if credit.direction == "purchase" else (control, other)
    return entry(booked, f"{label} {reference}", debit, credit_code, amount)


def draft_use(db, actor, credit_id, data: Application | CreditUse):
    ledger.require(actor, "preparer")
    ledger.lock_workspace(db, actor.tenant)
    invoice_id = str(data.invoice_id) if isinstance(data, Application) else None
    proposal = use_proposal(db, actor.tenant, credit_id, data.booked, data.amount, data.reference, invoice_id)
    evidence = {"kind": "credit_application" if invoice_id else "advance_refund",
                "credit_id": credit_id, "invoice_id": invoice_id, "amount": data.amount, "reference": data.reference}
    run = ledger.prepare(db, actor, f"credit-use:{data.reference.casefold()}", proposal, evidence)
    if invoice_id:
        db.flush()
        db.add(subledger.Allocation(tenant=actor.tenant, payment_run=run.id, invoice_run=invoice_id, amount=data.amount))
    return run


def validate_posting(db, run, proposal):
    evidence = run.evidence
    kind = evidence.get("kind")
    if kind in CREDIT_USES:
        expected = use_proposal(db, run.tenant, evidence["credit_id"], proposal.booked, evidence["amount"],
                                evidence["reference"], evidence["invoice_id"])
        if expected != proposal:
            raise ledger.LedgerError("Credit use no longer matches the approved proposal", 409)
    if kind == "credit_source" and evidence["credit_kind"] == "credit_note":
        note_invoice(db, run.tenant, evidence["original_invoice_id"], proposal.booked, evidence["amount"])
    if run.reversal_of:
        journal = db.get(Journal, (run.tenant, run.reversal_of))
        original = ledger.get_run(db, run.tenant, journal.run_id)
        original_kind = original.evidence.get("kind")
        if original_kind == "credit_source":
            if (usages(db, run.tenant, date.max, original.id).get(original.id)
                    or proposal.booked < latest_use(db, run.tenant, original.id)):
                raise ledger.LedgerError("Reverse credit uses before reversing the source, and preserve their dates", 409)
        elif original_kind in CREDIT_USES and proposal.booked < latest_use(db, run.tenant, original.evidence["credit_id"]):
            raise ledger.LedgerError("Credit reversal cannot precede later credit activity", 409)
        elif original_kind == "invoice":
            reversal = aliased(Journal)
            notes = (select(Journal.id).join(Run, and_(Run.tenant == Journal.tenant, Run.id == Journal.run_id))
                     .where(Journal.tenant == run.tenant, Run.evidence["kind"].as_string() == "credit_source",
                            Run.evidence["original_invoice_id"].as_string() == original.id,
                            ~select(reversal.id).where(reversal.tenant == Journal.tenant,
                                reversal.reversal_of == Journal.id, reversal.booked <= proposal.booked).exists()))
            if db.scalar(notes.limit(1)):
                raise ledger.LedgerError("Reverse associated credit notes before reversing this invoice", 409)
