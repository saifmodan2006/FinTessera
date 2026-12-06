---
name: month-end-review
description: Assemble a versioned close readiness packet using verified FinTessera workspace operations.
---

# Assemble a versioned close readiness packet

Requires a tenant-scoped workspace and an authenticated preparer. Approval operations require a separate approver. Use the corresponding FinTessera workspace view or its documented API operations.

Open Workflows and load the Month-end review packet. Save a new version, then start and advance the trial balance, bank, and invoice steps. Pause for the separate approver and retain the checkpoint results. Escalate open bank and invoice items without locking a financial period.

Keep original financial data in its workspace. If permissions or evidence are missing, stop and request accountant review. See [example](examples/example.md) and [tests](tests/cases.md).
