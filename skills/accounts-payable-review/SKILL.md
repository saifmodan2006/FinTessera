---
name: accounts-payable-review
description: Review outstanding posted supplier invoices when checking outstanding obligations and applied allocations.
---

When asked to review supplier invoices and applied payments, call run_accounting_check with name accounts-payable. Use a tenant-scoped reader credential. Inspect each posted journal link and remaining INR minor units. Use the reported scan limit when presenting totals. Refer discrepancies to the accountant for review.

See the [example](examples/example.md) and [test](tests/cases.md).
