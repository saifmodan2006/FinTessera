---
name: trial-balance
description: Read the persisted INR trial balance and check the accounting equation when reviewing books.
---

# trial balance

A workspace reader credential and optional through date. The gateway reads the configured tenant.

Call get_trial_balance or run fintessera reports. Verify debits equal credits and assets equal liabilities plus owner equity and cumulative earnings. Escalate differences without proposing a balancing plug.

Use synthetic data for tests. When working with private books, keep emitted fields to the minimum required by the reviewer. If required inputs or tool access are missing, stop and request them from the accountant. See [example](examples/example.md) and [checks](tests/cases.md).
