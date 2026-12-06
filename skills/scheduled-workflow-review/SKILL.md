---
name: scheduled-workflow-review
description: Review a recurring close workflow with verified FinTessera workspace operations.
---

# Review a recurring close workflow

In Workflows select a saved version, set the interval, and enable a schedule. Check the read-side results after the next run. Sign in as a separate approver to acknowledge review. Treat a failed run as an exception and inspect its previous checkpoint rather than retrying a financial mutation.

Use the approved workspace and keep records in their tenant. If evidence or access is missing, suspend the financial action and request accountant review. See [example](examples/example.md) and [test](tests/cases.md).
