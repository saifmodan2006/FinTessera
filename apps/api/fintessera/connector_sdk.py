"""Read-only sales invoice contract for independent connectors."""

from typing import Annotated, Literal, Protocol, Sequence

from pydantic import Field

from .ledger import LedgerError
from .schemas import Amount, Input, PostingDate, Reference


class ConnectorInfo(Input):
    id: Reference
    company: Reference
    authentication: Literal["local_file", "provider_reader"]
    operations: tuple[Literal["sales_invoice_list", "sales_invoice_readback"], ...]


class SalesInvoice(Input):
    external_id: Reference
    company: Reference
    customer: Reference
    booked: PostingDate
    currency: Literal["INR"]
    total_minor: Amount
    source_sha256: Annotated[str, Field(pattern=r"^[0-9a-f]{64}$")]


class InvoicePage(Input):
    rows: Annotated[list[SalesInvoice], Field(max_length=100)]
    next_offset: Annotated[int, Field(strict=True, ge=1)] | None = None


class SalesInvoiceReader(Protocol):
    def capabilities(self) -> ConnectorInfo: ...
    def invoices(self, *, offset: int = 0, limit: int = 100) -> InvoicePage: ...
    def invoice_readback(self, external_id: str) -> SalesInvoice: ...


def verify_sales_invoice_reader(reader: SalesInvoiceReader, company: str,
                                expected: Sequence[SalesInvoice]) -> int:
    """Verify a reader against an independently specified ordered synthetic export."""
    info = reader.capabilities()
    if info.company != company or set(info.operations) != {"sales_invoice_list", "sales_invoice_readback"}:
        raise ValueError("Connector capabilities do not match the sales invoice contract")

    observed_ids = set()
    offset = 0
    # One record per request exercises both a page boundary and the final short page.
    for record in expected:
        page = reader.invoices(offset=offset, limit=1)
        if len(page.rows) != 1:
            raise ValueError("Connector returned an incorrect page size")
        [row] = page.rows
        if row.external_id in observed_ids or row.company != company or row != record:
            raise ValueError("Invoice is duplicated, outside company scope, or differs from the fixture")
        if reader.invoice_readback(row.external_id) != row:
            raise ValueError("Exact invoice readback did not match the listed record")
        observed_ids.add(row.external_id)
        offset += 1
        if page.next_offset != (offset if offset < len(expected) else None):
            raise ValueError("Connector returned an incorrect next offset")

    end = reader.invoices(offset=offset, limit=1)
    if end.rows or end.next_offset is not None:
        raise ValueError("Connector returned records past the end of the expected fixture")
    missing = "missing-conformance-invoice"
    if missing in observed_ids:
        raise ValueError("The fixture must reserve missing-conformance-invoice for the negative lookup")
    try:
        reader.invoice_readback(missing)
    except LedgerError as exc:
        if exc.status == 404:
            return len(observed_ids)
        raise ValueError("Missing invoice readback must return 404") from exc
    raise ValueError("Connector returned a record for an absent invoice")
