"""Deterministic conversion of supported foreign invoice totals to paise."""

from decimal import Decimal, ROUND_HALF_EVEN, localcontext
from typing import Annotated, Literal

from pydantic import Field

from . import ledger
from .documents import prepare_invoice
from .models import Base
from .schemas import Input, Invoice, LIMIT, PostingDate, Reference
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
                        currency="INR", total=f"{minor // 100}.{minor % 100:02d}")
    source = ledger.digest({"origin": "foreign_invoice", "input": data.model_dump(mode="json"), "fx": quote})
    return prepare_invoice(db, actor, canonical, source, {"fx": quote})
