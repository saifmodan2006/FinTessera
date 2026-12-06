# Connector development

Use connectors.py as the entry point for connector capability metadata. External connectors receive operator configuration and should validate the endpoint and configured company before returning rows. Keep credentials out of reports, source fixtures and logs.

Normalize currency and represent monetary values with minor units or exact decimal input. Preserve the external ID, company and source provenance. Require documented linkages between readback evidence and any future write. A timeout after a write is not authorization to repeat it.

Develop against synthetic or officially supplied fixtures with documented redistribution terms. Verify invalid currency, duplicate IDs, permission denial, redirects, malformed responses and rate limits. Label fixture-only verification separately from results in an authorized sandbox or production instance.

The existing ERPNext and TallyPrime adapters, their contract tests, and the SDK source are starting points. See [Integrations](INTEGRATIONS.md) and [Security](SECURITY-MODEL.md).

## Build a standalone sales invoice reader

The development SDK exposes `SalesInvoiceReader` from `fintessera.connector_sdk`. Implement `capabilities()`, `invoices(offset=0, limit=100)`, and `invoice_readback(external_id)`. Declare the company and authentication method, return monetary totals as integer INR minor units, and attach a SHA-256 fingerprint of the source export or canonical retained evidence. Return records in stable order, supply `next_offset` only when another page exists, and use `LedgerError` with status 404 for a missing ID. The interface covers read-only INR sales invoices.

The sample local CSV reader needs no provider credential. Give it a normalized export for one company. It enforces unique references, stable ordering, exact INR precision, a 128 KiB input limit, and company scope.

```sh
python -m examples.connectors.csv_sales examples/connectors/sales-export.csv --company "Synthetic Books" --limit 1
python -m pytest tests/test_connector_sdk.py
```

For other adapters, use `verify_sales_invoice_reader(reader, company, expected)` with independently specified synthetic records in the expected sort order. It checks capability discovery, every page boundary, company scope, duplicate identifiers, exact record and readback parity, and the missing ID response. Network connectors should separately test authentication errors, rate limits, redirects and retry behavior against a local fixture or authorized sandbox.
