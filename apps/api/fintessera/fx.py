"""Deterministic conversion of supported foreign invoice totals to paise."""

from decimal import Decimal, ROUND_HALF_EVEN, localcontext
from typing import Annotated, Literal
from uuid import UUID

from pydantic import Field

from . import ledger, subledger
from .documents import prepare_invoice
from .models import Account, Base
from .schemas import Input, Invoice, LIMIT, PostingDate, Proposal, Reference
from sqlalchemy import Date, ForeignKey, String
from sqlalchemy.orm import Mapped, mapped_column
from datetime import date

Currency = Literal["USD", "EUR", "GBP", "JPY", "BHD"]
PRECISION = {"USD": 2, "EUR": 2, "GBP": 2, "JPY": 0, "BHD": 3}
RateText = Annotated[str, Field(pattern=r"^(0|[1-9][0-9]{0,7})(\.[0-9]{1,8})?$")]
AmountText = Annotated[str, Field(pattern=r"^(0|[1-9][0-9]{0,10})(\.[0-9]{1,3})?$")]


class FxRate(Base):
    __tablename__ = "fx_rates"
    tenant: Mapped[str] = mapped_column(ForeignKey("workspaces.id"), primary_key=True)
    booked: Mapped[date] = mapped_column(Date, primary_key=True)
    currency: Mapped[str] = mapped_column(String(3), primary_key=True)
    inr_per_unit: Mapped[str] = mapped_column(String(20))
    source: Mapped[str] = mapped_column(String(160))
    recorded_by: Mapped[str] = mapped_column(String(80))


class Rate(Input):
    booked: PostingDate
    currency: Currency
    inr_per_unit: RateText
    source: Annotated[str, Field(min_length=3, max_length=160)]


class Quote(Input):
    booked: PostingDate
    currency: Currency
    amount: AmountText


class ForeignInvoice(Quote):
    number: Reference
    party: Reference
    direction: Literal["sale", "purchase"]
    due: PostingDate | None = None


class Settlement(Quote):
    invoice_id: UUID
    reference: Reference


FX_ACCOUNTS = {
    "4100": ("Realized foreign exchange gain", "revenue"),
    "5100": ("Realized foreign exchange loss", "expense"),
}


def describe(row):
    return {"booked": row.booked.isoformat(), "currency": row.currency, "inr_per_unit": row.inr_per_unit,
            "source": row.source, "recorded_by": row.recorded_by}


def record_rate(db, actor, data):
    ledger.require(actor, "approver")
    revision = ledger.lock_workspace(db, actor.tenant)
    if Decimal(data.inr_per_unit) <= 0:
        raise ledger.LedgerError("An exchange rate must be greater than zero")
    row = db.get(FxRate, (actor.tenant, data.booked, data.currency))
    if row is not None:
        if row.source != data.source or Decimal(row.inr_per_unit) != Decimal(data.inr_per_unit):
            raise ledger.LedgerError("A different rate already exists for this currency and date", 409)
        return describe(row)
    row = FxRate(tenant=actor.tenant, **data.model_dump(), recorded_by=actor.name)
    db.add(row)
    ledger.audit(db, actor, revision, "fx_rate_recorded", data.currency, booked=data.booked.isoformat(), source=data.source)
    return describe(row)


def convert(db, tenant, data):
    raw = Decimal(data.amount)
    decimals = PRECISION[data.currency]
    if raw <= 0 or len(data.amount.partition(".")[2]) > decimals:
        raise ledger.LedgerError(f"{data.currency} requires a positive amount with at most {decimals} fractional digits")
    row = db.get(FxRate, (tenant, data.booked, data.currency))
    if row is None:
        raise ledger.LedgerError("No approved rate exists on this exact date", 404)
    with localcontext() as ctx:
        ctx.prec = 40
        minor = int((raw * Decimal(row.inr_per_unit) * 100).quantize(Decimal("1"), rounding=ROUND_HALF_EVEN))
    if not 0 < minor <= LIMIT:
        raise ledger.LedgerError("The converted amount is outside the INR posting limit")
    return {"rate": describe(row), "original_minor": int(raw.scaleb(decimals)), "original_precision": decimals,
            "base_currency": "INR", "base_minor": minor, "rounding": "half_even"}


def invoice(db, actor, data):
    ledger.require(actor, "preparer")
    quote = convert(db, actor.tenant, data)
    minor = quote["base_minor"]
    canonical = Invoice(direction=data.direction, number=data.number, party=data.party, booked=data.booked,
                        due=data.due, currency="INR", total=f"{minor // 100}.{minor % 100:02d}")
    source = ledger.digest({"origin": "foreign_invoice", "input": data.model_dump(mode="json", exclude_none=True),
                            "fx": quote})
    return prepare_invoice(db, actor, canonical, source, {"fx": quote})


def settlement(db, tenant, data):
    invoice_id = str(data.invoice_id)
    invoice = subledger.verify_payment(db, tenant, invoice_id, 0, data.booked)
    original = invoice.get("fx")
    if not original or original["rate"]["currency"] != data.currency:
        raise ledger.LedgerError("Settlement currency must match the foreign invoice", 409)
    previous = list(subledger.active_allocations(db, tenant, invoice_id))
    if any(item.evidence["kind"] != "fx_payment" for item in previous):
        raise ledger.LedgerError("Reverse existing INR allocations before applying foreign settlements", 409)
    prior_minor = sum(item.evidence["settlement"]["original_minor"] for item in previous)
    quote = convert(db, tenant, data)
    cumulative = prior_minor + quote["original_minor"]
    if cumulative > original["original_minor"]:
        raise ledger.LedgerError("Settlement exceeds the outstanding foreign amount", 409)
    with localcontext() as ctx:
        ctx.prec = 40
        cumulative_base = (Decimal(invoice["total"]) * cumulative / original["original_minor"]).quantize(
            Decimal("1"), rounding=ROUND_HALF_EVEN)
    carrying = int(cumulative_base) - invoice["paid"]
    if not 0 < carrying <= invoice["remaining"]:
        raise ledger.LedgerError("Settlement does not release a positive remaining INR carrying amount", 409)
    cash = quote["base_minor"]
    purchase = invoice["direction"] == "purchase"
    gain = carrying - cash if purchase else cash - carrying
    lines = ([{"account": "2000", "debit": carrying}, {"account": "1000", "credit": cash}] if purchase
             else [{"account": "1000", "debit": cash}, {"account": "1100", "credit": carrying}])
    if gain > 0:
        lines.append({"account": "4100", "credit": gain})
    if gain < 0:
        lines.append({"account": "5100", "debit": -gain})
    proposal = Proposal(booked=data.booked, memo=f"Foreign settlement for {invoice['number']}", lines=lines)
    evidence = {"kind": "fx_payment", "invoice_id": invoice_id, "amount": carrying,
                "reference": data.reference, "settlement": quote, "invoice_rate": original["rate"],
                "foreign_remaining_minor": original["original_minor"] - cumulative,
                "realized_gain_loss_minor": gain, "request": data.model_dump(mode="json")}
    return proposal, evidence


def draft_settlement(db, actor, data):
    ledger.require(actor, "preparer")
    ledger.lock_workspace(db, actor.tenant)
    proposal, evidence = settlement(db, actor.tenant, data)
    for line in proposal.lines:
        if line.account in FX_ACCOUNTS:
            name, kind = FX_ACCOUNTS[line.account]
            account = db.get(Account, (actor.tenant, line.account))
            if account is None:
                db.add(Account(tenant=actor.tenant, code=line.account, name=name, kind=kind))
            elif (account.name, account.kind) != (name, kind):
                raise ledger.LedgerError("The expected FX gain or loss account code is already in use", 409)
    db.flush()
    run = ledger.prepare(db, actor, f"payment:{data.reference.casefold()}", proposal, evidence)
    db.flush()
    db.add(subledger.Allocation(tenant=actor.tenant, payment_run=run.id, invoice_run=evidence["invoice_id"],
                                amount=evidence["amount"]))
    return run


def validate_settlement(db, run, approved):
    proposal, evidence = settlement(db, run.tenant, Settlement.model_validate(run.evidence["request"]))
    if proposal != approved or evidence != run.evidence:
        raise ledger.LedgerError("Foreign settlement changed. Prepare a fresh draft for the current balance", 409)
