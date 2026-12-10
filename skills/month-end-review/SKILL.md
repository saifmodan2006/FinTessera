---
name: month-end-review
description: Assemble a versioned close readiness packet using verified FinTessera workspace operations.
---

# Assemble a versioned close readiness packet

Requires a tenant-scoped workspace and an authenticated preparer. Approval operations require a separate approver. Use the corresponding FinTessera workspace view or its documented API operations.

Open Workflows, select the accounting month and supply normalized close evidence when available. Save a version and start it or schedule it. Review missing expected invoices, statement and purchase variances, possible duplicate scans and simulated adjustments. The read-scoped MCP tool `get_close_package` takes a prepared workflow run UUID and returns the saved packet, freshness status and reviewer fingerprint.

When the evidence is current, use the workspace to prepare any adjustment draft and obtain independent approval. If the packet is outdated, prepare a new run before approving an adjustment. Request separate sign-off and retain the exported package with the source records.

Keep original financial data in its workspace. If permissions or evidence are missing, stop and request accountant review. See [example](examples/example.md) and [tests](tests/cases.md).
