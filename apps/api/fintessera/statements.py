"""Reconcile a counterparty's itemized open balances with posted invoices."""

from typing import Annotated, Literal

from pydantic import Field, model_validator

from .ledger import LedgerError, digest
from .models import Run
from .schemas import Amount, Input, PostingDate, Reference
from .subledger import InvoiceDirection, invoice_rows, invoice_summary


class StatementLine(Input):
    invoice: Reference
    outstanding_minor: Amount


class Statement(Input):
    direction: InvoiceDirection
    party: Reference
    as_of: PostingDate
    currency: Literal["INR"]
    lines: Annotated[list[StatementLine], Field(max_length=500)]

    @model_validator(mode="after")
    def unique_invoices(self):
        if len({line.invoice.casefold() for line in self.lines}) != len(self.lines):
            raise ValueError("Statement invoice references must be unique")
        return self


class Difference(Input):
    invoice: str
    status: Literal["matched", "amount_difference", "statement_only", "books_only"]
    statement_minor: int
    books_minor: int
    difference_minor: int
    journal_id: str | None = None
    booked: PostingDate | None = None
    due: PostingDate | None = None
    original_currency: str | None = None


class StatementReport(Input):
    statement_sha256: str
    party: str
    direction: InvoiceDirection
    as_of: PostingDate
    currency: Literal["INR"] = "INR"
    statement_minor: int
    books_minor: int
    difference_minor: int
    needs_review: bool
    lines: list[Difference]


def reconcile(db, tenant, statement: Statement) -> StatementReport:
    external = {row.invoice.casefold(): row for row in statement.lines}
    query = invoice_rows(tenant, statement.as_of).where(
        Run.evidence["fields"]["direction"].as_string() == statement.direction)
    books = {}
    for run, journal_id, booked, paid in db.execute(query.execution_options(yield_per=200)):
        fields = run.evidence["fields"]
        if fields["party"].casefold() != statement.party.casefold():
            continue
        key = fields["number"].casefold()
        row = invoice_summary(run, journal_id, booked, int(paid))
        if key not in external and row["remaining"] == 0:
            continue
        if key in books:
            raise LedgerError("Multiple posted invoices share the same counterparty and reference", 409)
        books[key] = row
        if len(books) > 500:
            raise LedgerError("This counterparty exceeds the statement comparison limit of 500 invoice records", 409)

    lines = []
    for key in sorted(external.keys() | books.keys()):
        supplied = external.get(key)
        posted = books.get(key)
        statement_minor = supplied.outstanding_minor if supplied else 0
        books_minor = posted["remaining"] if posted else 0
        difference = statement_minor - books_minor
        if not posted:
            status = "statement_only"
        elif not supplied:
            status = "books_only"
        else:
            status = "amount_difference" if difference else "matched"
        related = {}
        if posted:
            related = {"journal_id": posted["journal_id"], "booked": posted["booked"], "due": posted.get("due"),
                       "original_currency": posted.get("fx", {}).get("rate", {}).get("currency", "INR")}
        lines.append(Difference(invoice=supplied.invoice if supplied else posted["number"], status=status,
                                statement_minor=statement_minor, books_minor=books_minor,
                                difference_minor=difference, **related))
    statement_total = sum(line.statement_minor for line in lines)
    books_total = sum(line.books_minor for line in lines)
    snapshot = statement.model_dump(mode="json", exclude={"lines"})
    snapshot["lines"] = [external[key].model_dump(mode="json") for key in sorted(external)]
    return StatementReport(statement_sha256=digest(snapshot), party=statement.party, direction=statement.direction,
                           as_of=statement.as_of, statement_minor=statement_total, books_minor=books_total,
                           difference_minor=statement_total - books_total,
                           needs_review=any(line.status != "matched" for line in lines), lines=lines)
