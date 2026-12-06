from collections import defaultdict
from typing import Annotated

from pydantic import Field, StringConstraints, field_validator

from .schemas import Amount, Input, PostingDate, Reference


class PurchaseRecord(Input):
    supplier_gstin: Annotated[str, StringConstraints(pattern=r"^[0-9]{2}[A-Z]{5}[0-9]{4}[A-Z][A-Z0-9]{3}$")]
    invoice_number: Reference
    invoice_date: PostingDate
    taxable_minor: Amount
    tax_minor: Amount


    @field_validator("supplier_gstin", mode="before")
    @classmethod
    def normalize_gstin(cls, value):
        return value.strip().upper() if isinstance(value, str) else value

class Reconciliation(Input):
    purchases: Annotated[list[PurchaseRecord], Field(max_length=300)]
    gstr2b: Annotated[list[PurchaseRecord], Field(max_length=300)]


def index(rows):
    grouped = defaultdict(list)
    for row in rows:
        # Preserve punctuation so distinct document identifiers stay distinct.
        grouped[(row.supplier_gstin.upper(), row.invoice_number.casefold())].append(row)
    return grouped


def compare(data):
    books, statement = index(data.purchases), index(data.gstr2b)
    entries = []
    summary = dict.fromkeys(("matched", "duplicate", "books_only", "statement_only", "discrepancy"), 0)
    for key in sorted(books.keys() | statement.keys()):
        left, right = books[key], statement[key]
        changes = []
        if len(left) > 1 or len(right) > 1:
            status = "duplicate"
        elif not left:
            status = "statement_only"
        elif not right:
            status = "books_only"
        else:
            changes = [field for field in ("invoice_date", "taxable_minor", "tax_minor")
                       if getattr(left[0], field) != getattr(right[0], field)]
            status = "discrepancy" if changes else "matched"
        summary[status] += 1
        entries.append({"supplier_gstin": key[0], "invoice_number": (left or right)[0].invoice_number,
                        "status": status, "differences": changes,
                        "purchases": left, "gstr2b": right})
    return {"currency": "INR", "summary": summary, "entries": entries}
