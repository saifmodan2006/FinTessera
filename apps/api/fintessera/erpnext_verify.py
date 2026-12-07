"""Read-only verification of a separately provisioned synthetic ERPNext company."""

from typing import Annotated, Literal

from pydantic import Field

from .ledger import LedgerError, digest
from .schemas import Amount, Input, LIMIT, Reference


class ExpectedInvoice(Input):
    direction: Literal["purchase", "sale"]
    external_id: Reference
    total_minor: Amount
    outstanding_minor: Annotated[int, Field(strict=True, ge=-LIMIT, le=LIMIT)]


class ExpectedVoucher(Input):
    type: Literal["Sales Invoice", "Purchase Invoice", "Journal Entry"]
    identifier: Reference
    balanced_minor: Amount


class ExpectedCompany(Input):
    company: Reference
    invoices: Annotated[list[ExpectedInvoice], Field(min_length=2, max_length=20)]
    vouchers: Annotated[list[ExpectedVoucher], Field(min_length=1, max_length=20)]
    minimum_accounts: Annotated[int, Field(strict=True, ge=1, le=500)] = 1


def collect(reader, page_size):
    results = []
    seen = set()
    for offset in range(0, 10000, page_size):
        page = reader(offset=offset, limit=page_size)
        for row in page:
            if row.external_id in seen:
                raise LedgerError("Repeated ERPNext identifier across pages", 502)
            seen.add(row.external_id)
        results.extend(page)
        if len(page) < page_size:
            return results
    raise LedgerError("ERPNext verification exceeded the bounded page count")


def verify(connector, expected: ExpectedCompany, *, page_size=20):
    if connector.company != expected.company:
        raise LedgerError("Configured company differs from the synthetic verification manifest")
    companies = connector.companies()
    if len(companies) != 1 or companies[0].default_currency != "INR":
        raise LedgerError("Expected a single accessible INR fixture company")
    accounts = collect(connector.accounts, page_size)
    if len(accounts) < expected.minimum_accounts:
        raise LedgerError("The fixture company has fewer posting accounts than expected")
    directions = ("sale", "purchase")
    if {item.direction for item in expected.invoices} != set(directions):
        raise LedgerError("The manifest needs expected supplier and customer invoices")
    invoice_counts = {}
    readbacks = 0
    for direction in directions:
        indexed = {row.external_id: row for row in collect(
            lambda **page: connector.open_invoice_records(direction, **page), page_size)}
        invoice_counts[direction] = len(indexed)
        for spec in (item for item in expected.invoices if item.direction == direction):
            row = indexed.get(spec.external_id)
            if row is None or (row.total_minor, row.outstanding_minor) != (spec.total_minor, spec.outstanding_minor):
                raise LedgerError(f"{direction.title()} invoice does not match the synthetic manifest")
            reread = connector.open_invoice_records(direction, external_id=spec.external_id)
            if reread != [row]:
                raise LedgerError("Exact ERPNext invoice readback differs from the paginated result")
            readbacks += 1
    ledger = collect(connector.general_ledger, page_size)
    if not ledger:
        raise LedgerError("Provision submitted ledger evidence in the synthetic company")
    known_accounts = {row.external_id for row in accounts}
    if any(row.account not in known_accounts for row in ledger):
        raise LedgerError("Ledger export references an account outside the readable posting chart")
    vouchers = 0
    for spec in expected.vouchers:
        rows = [row for row in ledger if (row.voucher_type, row.voucher_no) == (spec.type, spec.identifier)]
        reread = collect(lambda **page: connector.general_ledger(voucher_type=spec.type, voucher_no=spec.identifier, **page),
                         page_size)
        if not rows or reread != rows:
            raise LedgerError("Voucher readback differs from the paginated general ledger")
        debit = sum(row.debit_minor for row in rows)
        credit = sum(row.credit_minor for row in rows)
        if debit != credit or debit != spec.balanced_minor:
            raise LedgerError("ERPNext voucher does not match the expected debit and credit totals")
        vouchers += 1
    return {"manifest_sha256": digest(expected.model_dump(mode="json")), "declared_source": "operator-provisioned synthetic company",
            "companies": len(companies), "accounts": len(accounts), "invoices": invoice_counts, "ledger_rows": len(ledger),
            "verified_invoice_readbacks": readbacks, "verified_vouchers": vouchers, "page_size": page_size}
