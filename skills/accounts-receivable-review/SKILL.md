---
name: accounts-receivable-review
description: Review outstanding posted customer invoices when checking outstanding obligations and applied allocations.
---

When asked to review customer invoices and applied receipts, call run_accounting_check with name accounts-receivable. Use a tenant-scoped reader credential. Inspect each posted journal link and remaining INR minor units. Use the reported scan limit when presenting totals. Refer discrepancies to the accountant for review.

See the [example](examples/example.md) and [test](tests/cases.md).
