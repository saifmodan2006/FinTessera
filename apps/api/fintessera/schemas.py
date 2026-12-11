from datetime import date
import re
from typing import Annotated, Literal

from pydantic import BaseModel, BeforeValidator, ConfigDict, Field, model_validator


LIMIT = 1_000_000_000_000
Amount = Annotated[int, Field(strict=True, ge=0, le=LIMIT)]
Reference = Annotated[str, Field(pattern=r"^[A-Za-z0-9][A-Za-z0-9._:/ -]{0,79}$")]


def posting_date(value):
    if type(value) is date:
        return value
    if not isinstance(value, str) or not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", value):
        raise ValueError("Use a calendar date in YYYY-MM-DD format")
    return date.fromisoformat(value)


PostingDate = Annotated[date, BeforeValidator(posting_date)]

class Input(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class JournalLine(Input):
    account: Annotated[str, Field(pattern=r"^[0-9]{4}$")]
    debit: Amount = 0
    credit: Amount = 0

    @model_validator(mode="after")
    def one_side(self):
        if bool(self.debit) == bool(self.credit):
            raise ValueError("Each line requires exactly one positive amount")
        return self


class Proposal(Input):
    booked: PostingDate
    memo: Annotated[str, Field(min_length=1, max_length=160)]
    currency: Literal["INR"] = "INR"
    lines: Annotated[list[JournalLine], Field(min_length=2, max_length=40)]

    @model_validator(mode="after")
    def balanced(self):
        debit = sum(line.debit for line in self.lines)
        credit = sum(line.credit for line in self.lines)
        if debit != credit or debit > LIMIT:
            raise ValueError("Journal must balance within the transaction limit")
        return self


class Draft(Input):
    reference: Reference
    proposal: Proposal


class Invoice(Input):
    direction: Literal["purchase", "sale"]
    number: Reference
    party: Reference
    booked: PostingDate
    due: PostingDate | None = None
    currency: Literal["INR"]
    total: Annotated[str, Field(pattern=r"^(0|[1-9][0-9]{0,10})(\.[0-9]{1,2})?$")]

    def as_proposal(self):
        amount = to_minor(self.total)
        debit, credit = ("5000", "2000") if self.direction == "purchase" else ("1100", "4000")
        return Proposal(booked=self.booked, currency=self.currency,
                        memo=f"{self.direction.title()} invoice {self.number}"[:160],
                        lines=[JournalLine(account=debit, debit=amount),
                               JournalLine(account=credit, credit=amount)])


def to_minor(value: str):
    if not re.fullmatch(r"-?(0|[1-9][0-9]{0,10})(\.[0-9]{1,2})?", value):
        raise ValueError("Amounts must have at most two decimal places")
    negative = value.startswith("-")
    whole, _, fraction = value.lstrip("-").partition(".")
    amount = int(whole) * 100 + int(fraction.ljust(2, "0"))
    if not 0 < amount <= LIMIT:
        raise ValueError("Amount is outside the supported range")
    return -amount if negative else amount


def to_minor_or_zero(value: str):
    if value in {"0", "0.0", "0.00"}:
        return 0
    return to_minor(value)
