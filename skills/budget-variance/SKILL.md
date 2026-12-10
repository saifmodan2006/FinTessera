---
name: budget-variance
description: Compare a versioned company budget with posted actual movements and the corresponding prior fiscal period.
---

Use when asked to explain budget variances for a specific company, budget version and accounting window. Obtain the budget ID, version and fiscal month if needed. Confirm the current company using `list_companies`. Call `get_budget_variance` under a read-scoped credential.

For each account, state budget, actual, actual minus budget, and prior-year actual in the reported currency. An unbudgeted account has no variance. Flag any incomplete monthly coverage before comparing a full year. Verify a material contribution using the returned journal ID with `verify_posted_voucher`. If the budget is unavailable or the period is ambiguous, ask the operator for the authorized budget and period. Do not post a correction.

[Example](examples/example.md) · [Verification](tests/cases.md)
