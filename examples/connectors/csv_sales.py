"""Example connector for a local, normalized sales export."""

import argparse
import csv
from hashlib import sha256
from io import StringIO
from pathlib import Path

from pydantic import ValidationError

from fintessera.connector_sdk import ConnectorInfo, InvoicePage, SalesInvoice
from fintessera.ledger import LedgerError
from fintessera.schemas import to_minor


MAX_BYTES = 128 * 1024
COLUMNS = ["reference", "company", "customer", "booked", "currency", "total"]


class CsvSalesReader:
    def __init__(self, source: Path, company: str):
        self.info = ConnectorInfo(id="csv-sales", company=company, authentication="local_file",
                                  operations=("sales_invoice_list", "sales_invoice_readback"))
        with source.open("rb") as file:
            raw = file.read(MAX_BYTES + 1)
        if len(raw) > MAX_BYTES:
            raise LedgerError("Sales export exceeds 128 KiB", 413)
        export_hash = sha256(raw).hexdigest()
        self.records = {}
        try:
            export = csv.DictReader(StringIO(raw.decode("utf-8-sig"), newline=""), strict=True)
            if export.fieldnames != COLUMNS:
                raise ValueError
            for row in export:
                if None in row or None in row.values():
                    raise ValueError
                record = SalesInvoice(external_id=row["reference"], company=row["company"], customer=row["customer"],
                                      booked=row["booked"], currency=row["currency"],
                                      total_minor=to_minor(row["total"]), source_sha256=export_hash)
                if record.company != self.info.company or record.external_id in self.records:
                    raise ValueError
                self.records[record.external_id] = record
        except (csv.Error, ValueError):
            raise LedgerError("Use an INR sales export with unique references from the configured company") from None
        self.ordered = sorted(self.records.values(), key=lambda row: (row.booked, row.external_id))

    def capabilities(self):
        return self.info.model_copy()

    def invoices(self, *, offset=0, limit=100):
        if type(offset) is not int or offset < 0 or type(limit) is not int or not 1 <= limit <= 100:
            raise LedgerError("Use a nonnegative offset and a page size from 1 to 100")
        end = offset + limit
        return InvoicePage(rows=[row.model_copy() for row in self.ordered[offset:end]],
                           next_offset=end if end < len(self.ordered) else None)

    def invoice_readback(self, external_id):
        try:
            return self.records[external_id].model_copy()
        except (KeyError, TypeError):
            raise LedgerError("Sales invoice not found in the configured export", 404) from None


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("--company", required=True)
    parser.add_argument("--offset", type=int, default=0)
    parser.add_argument("--limit", type=int, default=100)
    args = parser.parse_args()
    try:
        connector = CsvSalesReader(args.source, args.company)
        print(connector.invoices(offset=args.offset, limit=args.limit).model_dump_json(indent=2))
    except (OSError, LedgerError, ValidationError):
        parser.exit(1, "Could not read the configured sales export. Check the path, format, company and page settings.\n")
