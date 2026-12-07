"""Compare two normalized accounting exports without connecting to their ledgers."""

from collections import defaultdict
from csv import DictReader, Error as CsvError
from datetime import date
from io import StringIO
from pathlib import Path
from typing import Annotated, Literal

from pydantic import Field, TypeAdapter

from .connector_sdk import SalesInvoice
from .ledger import LedgerError, digest
from .schemas import Amount, Input, LIMIT, PostingDate, Reference

Currency = Literal["INR", "USD", "EUR", "GBP", "JPY", "BHD"]
SignedAmount = Annotated[int, Field(strict=True, ge=-LIMIT, le=LIMIT)]
AccountType = Literal["asset", "liability", "equity", "revenue", "expense"]
Direction = Literal["purchase", "sale"]
MAX_CSV_BYTES = 4 * 1024 * 1024


class AccountRow(Input):
    code: Reference
    kind: AccountType


class OpeningRow(Input):
    account: Reference
    currency: Currency
    amount_minor: SignedAmount


class JournalRow(Input):
    external_id: Reference
    booked: PostingDate
    currency: Currency
    account: Reference
    debit_minor: Amount
    credit_minor: Amount


class InvoiceRow(Input):
    external_id: Reference
    booked: PostingDate
    currency: Currency
    party: Reference
    direction: Direction
    total_minor: Amount
    journal_id: Reference | None


class AllocationRow(Input):
    external_id: Reference
    invoice_id: Reference
    journal_id: Reference
    currency: Currency
    amount_minor: Amount


class PeriodRow(Input):
    start: PostingDate
    end: PostingDate
    locked: Annotated[bool, Field(strict=True)]


class Export(Input):
    accounts: Annotated[list[AccountRow], Field(min_length=1, max_length=1000)]
    opening_balances: Annotated[list[OpeningRow], Field(max_length=1000)]
    journals: Annotated[list[JournalRow], Field(max_length=5000)]
    invoices: Annotated[list[InvoiceRow], Field(max_length=3000)]
    allocations: Annotated[list[AllocationRow], Field(max_length=5000)]
    periods: Annotated[list[PeriodRow], Field(max_length=100)]


class Comparison(Input):
    source: Export
    target: Export
    account_mapping: Annotated[dict[Reference, Reference], Field(max_length=1000)] = Field(default_factory=dict)
    tolerance_minor: Annotated[dict[Currency, Annotated[int, Field(strict=True, ge=0, le=1000)]],
                               Field(max_length=6)] = Field(default_factory=dict)


FORMATS = {"accounts": AccountRow, "opening_balances": OpeningRow, "journals": JournalRow,
           "invoices": InvoiceRow, "allocations": AllocationRow, "periods": PeriodRow}


def read_limited(path):
    with path.open("rb") as handle:
        raw = handle.read(MAX_CSV_BYTES + 1)
    if len(raw) > MAX_CSV_BYTES:
        raise ValueError("Export file exceeds 4 MiB")
    return raw.decode("utf-8-sig")


def csv_rows(path, columns):
    reader = DictReader(StringIO(read_limited(path), newline=""), strict=True)
    if reader.fieldnames is None or len(reader.fieldnames) != len(columns) or set(reader.fieldnames) != columns:
        raise ValueError("Use the documented CSV column names")
    for index, row in enumerate(reader):
        if index >= 5000 or None in row or any(value is None for value in row.values()):
            raise ValueError("CSV row count or column count exceeds the supported format")
        yield row


def connector_invoices(directory):
    reader = TypeAdapter(Annotated[list[SalesInvoice], Field(max_length=3000)])
    rows = reader.validate_json(read_limited(directory / "sales_invoices.json"))
    if len({item.company for item in rows}) > 1:
        raise ValueError("Use one connector company per migration export")
    mapping = {}
    for row in csv_rows(directory / "invoice_journal_links.csv", {"external_id", "journal_id"}):
        if row["external_id"] in mapping:
            raise ValueError("Duplicate connector invoice link")
        mapping[row["external_id"]] = row["journal_id"]
    if set(mapping) - {row.external_id for row in rows}:
        raise ValueError("Connector invoice link does not identify an invoice")
    return [
        InvoiceRow(external_id=row.external_id, booked=row.booked, currency=row.currency, party=row.customer,
                   direction="sale", total_minor=row.total_minor, journal_id=mapping.get(row.external_id))
        for row in rows
    ]


def read_export(directory: Path):
    data = {}
    for table, schema in FORMATS.items():
        path = directory / f"{table}.csv"
        columns = set(schema.model_fields)
        try:
            if table == "invoices" and not path.exists() and (directory / "sales_invoices.json").is_file():
                data[table] = connector_invoices(directory)
                continue
            entries = []
            for row in csv_rows(path, columns):
                for field in ("amount_minor", "debit_minor", "credit_minor", "total_minor"):
                    if field in row:
                        value = row[field]
                        if len(value) > 14 or not value.removeprefix("-").isascii() or not value.removeprefix("-").isdecimal():
                            raise ValueError("Amounts must be integer minor units")
                        row[field] = int(value)
                if table == "periods":
                    row["locked"] = {"true": True, "false": False}[row["locked"]]
                if table == "invoices" and row["journal_id"] == "":
                    row["journal_id"] = None
                entries.append(schema.model_validate(row))
            data[table] = entries
        except (OSError, UnicodeError, CsvError, ValueError, KeyError) as exc:
            raise LedgerError(f"Invalid or missing migration table {path.name}") from exc
    return Export.model_validate(data)


def compare(values: Comparison):
    findings = []

    def issue(severity, category, key, source=None, target=None, side=None):
        findings.append({"severity": severity, "category": category, "key": str(key),
                         "source": source, "target": target, "side": side})

    def state(data, side, mapping):
        def unique(items, key, category):
            indexed = {}
            for item in items:
                index = key(item)
                row = item.model_dump(mode="json")
                if index in indexed:
                    issue("critical", f"duplicate_{category}", index, target=row, side=side)
                indexed[index] = row
            return indexed

        raw_codes = {entry.code for entry in data.accounts}
        accounts = unique(data.accounts, lambda row: mapping.get(row.code, row.code), "account")
        opening = unique(data.opening_balances, lambda row: (mapping.get(row.account, row.account), row.currency), "opening")
        invoices = unique(data.invoices, lambda row: row.external_id, "invoice")
        allocations = unique(data.allocations, lambda row: row.external_id, "allocation")
        periods = unique(data.periods, lambda row: (row.start.isoformat(), row.end.isoformat()), "period")
        journals = defaultdict(list)
        applied = defaultdict(int)
        payment_allocations = defaultdict(int)
        parties = defaultdict(int)
        opening_by_currency = defaultdict(int)
        for row in data.opening_balances:
            opening_by_currency[row.currency] += row.amount_minor
        for currency, total in sorted(opening_by_currency.items()):
            if total:
                issue("critical", "unbalanced_opening", currency, source=0, target=total, side=side)
        for row in data.journals:
            journals[row.external_id].append(row)
        for group, rows in journals.items():
            debit = sum(row.debit_minor for row in rows)
            credit = sum(row.credit_minor for row in rows)
            units = {row.currency for row in rows}
            dates = {row.booked for row in rows}
            detail = {"debit_minor": debit, "credit_minor": credit, "currencies": sorted(units),
                      "dates": sorted(day.isoformat() for day in dates)}
            if (debit != credit or not debit or len(units) != 1 or len(dates) != 1
                    or any(bool(row.debit_minor) == bool(row.credit_minor) for row in rows)):
                issue("critical", "journal_integrity", group, target=detail, side=side)
            if any(not any(period.start <= day <= period.end for period in data.periods) for day in dates):
                issue("critical", "posting_outside_period", group, target=detail["dates"], side=side)
        opened_through = None
        for period in sorted(data.periods, key=lambda row: (row.start, row.end)):
            if period.start > period.end or (opened_through is not None and period.start <= opened_through):
                issue("critical", "invalid_period_range", period.start, target=period.model_dump(mode="json"), side=side)
            opened_through = max(opened_through or date.min, period.end)
        for row in [*data.opening_balances, *data.journals]:
            if row.account not in raw_codes:
                issue("critical", "unknown_posting_account", row.account, target=row.model_dump(mode="json"), side=side)
        for row in data.allocations:
            invoice = invoices.get(row.invoice_id)
            payment = journals.get(row.journal_id, [])
            if (not invoice or not payment or row.currency != invoice["currency"] or row.journal_id == invoice["journal_id"]
                    or any(entry.currency != row.currency or entry.booked.isoformat() < invoice["booked"] for entry in payment)
                    or not row.amount_minor):
                issue("critical", "invalid_allocation_relationship", row.external_id, target=row.model_dump(mode="json"), side=side)
                continue
            applied[row.invoice_id] += row.amount_minor
            payment_allocations[row.journal_id] += row.amount_minor
        for identifier, used in payment_allocations.items():
            posted = sum(row.debit_minor for row in journals[identifier])
            if used > posted:
                issue("critical", "payment_overallocated", identifier, source=posted, target=used, side=side)
        for row in data.invoices:
            posting = journals.get(row.journal_id, [])
            if not posting or not row.total_minor or any(entry.booked != row.booked or entry.currency != row.currency for entry in posting):
                issue("critical", "missing_invoice_journal", row.external_id, target=row.model_dump(mode="json"), side=side)
            remaining = row.total_minor - applied[row.external_id]
            if remaining < 0:
                issue("critical", "invoice_overallocated", row.external_id, source=row.total_minor,
                      target=applied[row.external_id], side=side)
            parties[(row.direction, row.party, row.currency)] += remaining
        journal_lines = {key: sorted((mapping.get(row.account, row.account), row.booked.isoformat(), row.currency,
                                      row.debit_minor, row.credit_minor) for row in rows) for key, rows in journals.items()}
        return {"accounts": {key: row["kind"] for key, row in accounts.items()},
                "opening_balances": {key: row["amount_minor"] for key, row in opening.items()},
                "journals": journal_lines, "invoices": invoices, "allocations": allocations,
                "periods": {key: row["locked"] for key, row in periods.items()}, "counterparty_balances": dict(parties)}

    source_codes = {row.code for row in values.source.accounts}
    target_codes = {row.code for row in values.target.accounts}
    mapping = values.account_mapping
    if set(mapping) - source_codes or set(mapping.values()) - target_codes:
        issue("critical", "mapping_unknown_account", "account_mapping", sorted(set(mapping) - source_codes),
              sorted(set(mapping.values()) - target_codes))
    mapped = [mapping.get(code, code) for code in sorted(source_codes)]
    if len(set(mapped)) != len(mapped):
        issue("critical", "mapping_collision", "account_mapping", mapping)
    left = state(values.source, "source", mapping)
    right = state(values.target, "target", {})
    counts = {}
    for category, expected in left.items():
        observed = right[category]
        counts[category] = {"source": len(expected), "target": len(observed)}
        for key in sorted(expected.keys() | observed.keys()):
            source, target = expected.get(key), observed.get(key)
            if source == target:
                continue
            tolerance = values.tolerance_minor.get(key[-1], 0) if category in ("opening_balances", "counterparty_balances") else 0
            within_tolerance = (type(source) is int and type(target) is int and abs(source - target) <= tolerance)
            issue("info" if within_tolerance else "error", category, key, source, target)
    counts["journal_lines"] = {"source": len(values.source.journals), "target": len(values.target.journals)}
    severity = dict.fromkeys(("critical", "error", "info"), 0)
    for row in findings:
        severity[row["severity"]] += 1
    return {"format": "fintessera.migration-verification/v1",
            "status": "differences" if severity["critical"] or severity["error"] else "matched",
            "fingerprints": {"source": digest(values.source.model_dump(mode="json")), "target": digest(values.target.model_dump(mode="json")),
                             "configuration": digest([mapping, values.tolerance_minor])},
            "counts": counts, "severity": severity, "findings": findings}
