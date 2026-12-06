---
name: bank-reconciliation
description: Review exact cash-side match candidates and escalate unmatched bank rows.
---

# bank reconciliation

Authorized access to the relevant workspace and signed-amount CSV with stable bank references.

Use Bank reconciliation to import CSV as a preparer. Review reasons for candidates from the bank reconciliation agent or inline suggestions. Compare dates, memo and evidence. Only a human approver should confirm an exact match. Leave unmatched rows in review.

Use synthetic data for tests. When working with private books, keep emitted fields to the minimum required by the reviewer. If required inputs or tool access are missing, stop and request them from the accountant. See [example](examples/example.md) and [checks](tests/cases.md).
