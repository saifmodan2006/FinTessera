---
name: accounts-receivable-review
description: Review outstanding posted customer invoices when checking outstanding obligations and applied allocations.
---

When asked to review customer invoices and applied receipts, call run_accounting_check with name accounts-receivable. Use a tenant-scoped reader credential. Inspect each posted journal link and remaining INR minor units. Use the reported scan limit when presenting totals. Refer discrepancies to the accountant for review.

For an aging request, ask for the reporting date if it is absent. If the MCP client offers `get_invoice_aging`, call it with `direction: sale` and that date as `as_of`. Sum the overdue buckets for collection review and verify that all buckets, including `unknown_due`, reconcile to `outstanding_minor`. Refer unexplained differences or overdue obligations to the accountant. If the aging tool is unavailable, report the available invoice balances and surface the missing capability.

See the [example](examples/example.md) and [test](tests/cases.md).

For a customer statement, use `reconcile_counterparty_statement` if available. Supply sale direction, the customer, statement date and itemized INR minor-unit balances. Review amount mismatches and missing references even when the total difference is zero.
