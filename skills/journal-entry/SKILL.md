---
name: journal-entry
description: Validate and simulate a balanced INR journal before asking an accountant to approve a draft.
---

# journal entry

A dated INR journal, open fiscal period, chart account codes, and integer minor units. One side per line, equal debit and credit totals.

Use get_chart_of_accounts to confirm account codes. Run simulate_transaction with the exact proposal. Present the digest and statement changes. Use the authenticated workspace to prepare a draft. Send a separate approver to the Approvals view. Never approve or post through an agent.

Use synthetic data for tests. When working with private books, keep emitted fields to the minimum required by the reviewer. If required inputs or tool access are missing, stop and request them from the accountant. See [example](examples/example.md) and [checks](tests/cases.md).
