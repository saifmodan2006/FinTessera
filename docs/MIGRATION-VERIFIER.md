# Accounting migration verification

Prepare normalized source and target export directories. Give the same historical document and transaction its stable external identifier in both exports. Use a separate reviewed JSON configuration for source-to-target account mappings and optional tolerances by currency.

| UTF-8 CSV file | Columns |
| --- | --- |
| `accounts.csv` | code, kind |
| `opening_balances.csv` | account, currency, amount_minor |
| `journals.csv` | external_id, booked, currency, account, debit_minor, credit_minor |
| `invoices.csv` | external_id, booked, currency, party, direction, total_minor, journal_id |
| `allocations.csv` | external_id, invoice_id, journal_id, currency, amount_minor |
| `periods.csv` | start, end, locked |

Supply headers even for empty tables. Dates use YYYY-MM-DD, booleans use lowercase `true` or `false`, and amounts are integer minor units in the stated currency. Positive signed opening amounts are debit balances and negative amounts are credit balances. Journal debit and credit columns are both unsigned. Use one row per journal line and repeat the journal external identifier on each line.

In place of `invoices.csv`, the CLI can read `sales_invoices.json` as an array in the existing connector sales-invoice contract, plus `invoice_journal_links.csv` containing `external_id,journal_id`. The remaining tables still come from the normalized export. A missing historical link appears as a discrepancy.

```sh
fintessera verify-migration ./source ./target --config reviewed-mapping.json
```

A configuration may include `{"account_mapping":{"1000":"1010"},"tolerance_minor":{"INR":1}}`. Tolerances apply only to opening and counterparty balances and stay visible as informational findings. Journal lines, invoice amounts, and allocation records remain exact. CLI exit codes are 0 for agreement within configuration, 1 for invalid inputs, and 2 for material accounting differences. Use the composite action at `extensions/github-action/migration` after installing the trusted FinTessera CLI. Its report is saved in the runner's temporary directory and can be uploaded to a restricted artifact destination.

The authenticated API `POST /migration/verify`, SDK `verifyMigration`, and read-only MCP `verify_accounting_migration` accept the normalized models. The report includes both input fingerprints, configuration fingerprint, row counts, discrepancies and comparison values. Review the scope of the underlying exports before accepting a match. The verifier checks supplied evidence, rather than establishing source completeness, account mapping correctness or statutory treatment on its own.
