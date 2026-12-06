---
name: payment-allocation
description: Apply a partial INR payment to a posted invoice using verified FinTessera workspace operations.
---

# Apply a partial INR payment to a posted invoice

Requires a tenant-scoped workspace and an authenticated preparer. Approval operations require a separate approver. Use the corresponding FinTessera workspace view or its documented API operations.

Open Invoices and select a posted invoice. Use Allocate payment to prepare a positive signed-side payment within the outstanding amount. Review the journal and require a separate approver. After posting, compare the invoice remaining balance and verification. Reverse a payment through the approved reversal workflow if needed.

Keep original financial data in its workspace. If permissions or evidence are missing, stop and request accountant review. See [example](examples/example.md) and [tests](tests/cases.md).
