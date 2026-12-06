---
name: accounts-payable-review
description: Review outstanding posted supplier invoices when checking outstanding obligations and applied allocations.
---

When asked to review supplier invoices and applied payments, call run_accounting_check with name accounts-payable. Use a tenant-scoped reader credential. Inspect each posted journal link and remaining INR minor units. Use the reported scan limit when presenting totals. Refer discrepancies to the accountant for review.

For an aging request, ask for the reporting date if it is absent. If the MCP client offers `get_invoice_aging`, call it with `direction: purchase` and that date as `as_of`. Reconcile the sum of aging buckets to `outstanding_minor`, retain `unknown_due` as a separate amount, and use `list_posted_invoices` with `through` set to the same date to inspect journal references. If the aging tool is unavailable, report the available invoice balances and surface the missing capability.

See the [example](examples/example.md) and [test](tests/cases.md).
