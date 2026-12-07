# Integrations

## Local CSV bank statements

Use the Bank reconciliation view or POST text/csv to /bank/import as a preparer. Use the columns reference, booked, amount and memo. Positive amounts are deposits, negative amounts are withdrawals. The date is ISO formatted and amounts allow two decimals. Use a single bank feed per workspace because the bank account maps to ledger account 1000. Duplicate rows are idempotent, and conflicting rows using the same reference are rejected.

## ERPNext

Configure FINTESSERA_ERPNEXT_ORIGIN, FINTESSERA_ERPNEXT_COMPANY, FINTESSERA_ERPNEXT_KEY, and FINTESSERA_ERPNEXT_SECRET with a read-only API user scoped to the configured company. Run fintessera erpnext-invoices. The connector fetches up to 100 recent submitted INR sales invoices, segmenting by company, excluding returns and preserving invoice IDs and tax totals. It emits normalized results to stdout. Scope credentials carefully and handle output as financial data.

Run `fintessera erpnext-accounts` to list active posting accounts for the configured company. An isolated ERPNext v16.62.0 sandbox verified scoped authentication, company discovery, normalization of 67 posting accounts, empty invoice and ledger queries, and a missing invoice response. Populated invoice and ledger results and successful exact invoice readback have fixture coverage. Validate the document fields and permissions of your specific ERPNext instance before use. [Sandbox results](erpnext-sandbox-v0.5.0.json) · [Frappe API reference](https://docs.frappe.io/framework/user/en/api/rest)

The development adapter adds explicit `--offset` and `--limit` options to the accounts, sales invoices, and general ledger commands. For example, use `fintessera erpnext-accounts --offset 20 --limit 20` for the second page. Increment the offset by the page size and stop when the response is shorter than the requested limit. Export during a stable reporting window and reconcile external IDs, since records inserted or removed during an export can move between offset pages. HTTP 429 produces a rate-limit error for the operator and the connector leaves retry timing to the caller. Pagination has HTTP fixture coverage. [Frappe pagination](https://docs.frappe.io/framework/user/en/api/rest)

### Populated synthetic company verification

An authorized operator can run `fintessera erpnext-verify-synthetic expected.json --page-size 1` against an already provisioned disposable HTTPS environment. Use a fixture manifest with `company`, `minimum_accounts`, `invoices` (direction, external_id, total_minor, outstanding_minor) and `vouchers` (type, identifier, balanced_minor). Include supplier and customer invoices and at least one submitted voucher. The command uses the existing ERPNext read credentials, checks scoped pagination and exact readback, and reports counts and a manifest fingerprint. The populated scenarios are verified against HTTP fixtures. Provisioning of an authorized populated ERPNext sandbox remains open. [Tracking issue](https://github.com/saifmodan2006/FinTessera/issues/11)

## Local MCP

Run fintessera mcp from a client that supports stdio. Provide an initialized FINTESSERA_DATABASE_URL and a read-only FINTESSERA_TOKEN through the client's environment. Use the absolute installed CLI path if the environment has no shared PATH. See [the configuration example](../examples/mcp.json).

The official Python SDK handshake, discovery, tool calls, validation and absence of financial write tools are tested. Specific client configuration import was not smoke-tested.

## GSTR-2B comparison

Download authorized data from the GST portal and normalize B2B purchase invoices to the fixture format. Supply the two lists in a single JSON file. Match keys use supplier GSTIN and a case-insensitive invoice number. The result flags missing rows, duplicate keys, and differences in date, taxable amount or tax amount. This workflow compares supplied data and has no effect on the ledger, credit eligibility or returns. [GST portal GSTR-2B manual](https://tutorial.gst.gov.in/userguide/returns/Manual_gstr2b.htm)
## TallyPrime ledger masters

Export accounting ledger masters as UTF-8 XML from an authorized local TallyPrime company. Run the file reader locally.

    fintessera tally-ledgers fixtures/tally-ledgers.xml --company "Riverstone Studio"

The result contains ledger names, parent groups, available GUIDs, and the source hash. Company is an operator-supplied label because the fixture contract does not verify the export company. The adapter opens no listening service. The supported fixture is synthetic, and an authorized TallyPrime installation is needed for end-to-end verification. [TallyPrime export guide](https://help.tallysolutions.com/export-data-in-tally/)

## Additional MCP tooling

The stdio server also lists posted invoices, review exceptions, workflow runs and connector capabilities, and retrieves a posted evidence graph. Its five new tools are read-only.

## TypeScript SDK on main

Use `connectors()` for the same capability catalog and `reportEvidence(through)` to inspect the journal contributions behind a dated trial balance. Both work with a workspace reader token. The report includes a `truncated` field for consumers that need to distinguish a complete contribution list from the first 100 entries. [SDK examples](https://github.com/saifmodan2006/FinTessera/tree/main/packages/sdk)

## Skill bundle

From the checkout or an unpacked skill bundle, use fintessera skills list to see the available playbooks. Install a selected local playbook by running fintessera skills install payment-allocation --target <client-skill-directory>. Add --root if the unpacked skills directory is elsewhere. The installer copies reviewed Markdown files and rejects an existing installation instead of overwriting it.
