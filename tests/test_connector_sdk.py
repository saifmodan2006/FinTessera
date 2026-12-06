from hashlib import sha256
from pathlib import Path

import pytest

from examples.connectors.csv_sales import CsvSalesReader
from fintessera.connector_sdk import SalesInvoice, verify_sales_invoice_reader
from fintessera.ledger import LedgerError


EXPORT = Path(__file__).parents[1] / "examples/connectors/sales-export.csv"


def test_example_reader_conforms_to_independent_fixture():
    digest = sha256(EXPORT.read_bytes()).hexdigest()
    common = {"company": "Synthetic Books", "currency": "INR", "source_sha256": digest}
    rows = [SalesInvoice(**common, external_id="INV-01", customer="Meadow Studio", booked="2026-07-03", total_minor=10125),
            SalesInvoice(**common, external_id="INV-02", customer="Lantern Studio", booked="2026-07-04", total_minor=7301)]
    reader = CsvSalesReader(EXPORT, "Synthetic Books")
    assert verify_sales_invoice_reader(reader, "Synthetic Books", rows) == 2
    returned = reader.invoices(limit=1).rows[0]
    returned.customer = "Unrecorded name"
    assert reader.invoice_readback("INV-01") == rows[0]
    with pytest.raises(ValueError):
        verify_sales_invoice_reader(reader, "Synthetic Books", rows[:1])


@pytest.mark.parametrize("new_row", [
    "INV-01,Synthetic Books,Other,2026-07-04,INR,1.00",
    "INV-03,Other Books,Other,2026-07-04,INR,1.00",
    "INV-03,Synthetic Books,Other,2026-07-04,INR,1.001",
])
def test_example_reader_rejects_invalid_scope_duplicate_and_amount(tmp_path, new_row):
    invalid = tmp_path / "invalid.csv"
    invalid.write_bytes(EXPORT.read_bytes() + new_row.encode() + b"\n")
    with pytest.raises(LedgerError):
        CsvSalesReader(invalid, "Synthetic Books")
