# Integrations

## Local CSV bank statements

Use the Bank reconciliation view or POST text/csv to /bank/import as a preparer. Use the columns reference, booked, amount and memo. Positive amounts are deposits, negative amounts are withdrawals. The date is ISO formatted and amounts allow two decimals. Use a single bank feed per workspace because the bank account maps to ledger account 1000. Duplicate rows are idempotent, and conflicting rows using the same reference are rejected.

## ERPNext

Configure FINTESSERA_ERPNEXT_ORIGIN, FINTESSERA_ERPNEXT_COMPANY, FINTESSERA_ERPNEXT_KEY, and FINTESSERA_ERPNEXT_SECRET with a read-only API user scoped to the configured company. Run fintessera erpnext-invoices. The connector fetches up to 100 recent submitted INR sales invoices, segmenting by company, excluding returns and preserving invoice IDs and tax totals. It emits normalized results to stdout. Scope credentials carefully and handle output as financial data.

Verification is limited to HTTP contract fixtures. Validate the document fields and permissions of your specific ERPNext instance before use. [Frappe API reference](https://docs.frappe.io/framework/user/en/api/rest)

## Local MCP

Run fintessera mcp from a client that supports stdio. Provide an initialized FINTESSERA_DATABASE_URL and a read-only FINTESSERA_TOKEN through the client's environment. Use the absolute installed CLI path if the environment has no shared PATH. See [the configuration example](../examples/mcp.json).

The official Python SDK handshake, discovery, tool calls, validation and absence of financial write tools are tested. Specific client configuration import was not smoke-tested.

## GSTR-2B comparison

Download authorized data from the GST portal and normalize B2B purchase invoices to the fixture format. Supply the two lists in a single JSON file. Match keys use supplier GSTIN and a case-insensitive invoice number. The result flags missing rows, duplicate keys, and differences in date, taxable amount or tax amount. This workflow compares supplied data and has no effect on the ledger, credit eligibility or returns. [GST portal GSTR-2B manual](https://tutorial.gst.gov.in/userguide/returns/Manual_gstr2b.htm)
