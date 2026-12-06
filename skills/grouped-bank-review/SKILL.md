---
name: grouped-bank-review
description: Match a bank entry to two approved cash journals using verified FinTessera workspace operations.
---

# Match a bank entry to two approved cash journals

Requires a tenant-scoped workspace and an authenticated preparer. Approval operations require a separate approver. Use the corresponding FinTessera workspace view or its documented API operations.

Open Bank reconciliation. Inspect the exact signed sum and dates, and confirm a two-journal group only after checking corroborating bank evidence. The accounting approver performs the match. If a journal was used already, reload the available suggestions.

Keep original financial data in its workspace. If permissions or evidence are missing, stop and request accountant review. See [example](examples/example.md) and [tests](tests/cases.md).
