---
name: voucher-readback-verification
description: Compare a posted journal to its approved proposal and source evidence after posting.
---

# voucher readback verification

A posted journal UUID, authorized reader, and the original approval context.

Call verify_posted_voucher or fintessera verify with the journal UUID. Check status, both digests, source evidence and the approver. Escalate a mismatch or missing record and avoid retrying the original posting. A corrective entry requires a new approval.

Use synthetic data for tests. When working with private books, keep emitted fields to the minimum required by the reviewer. If required inputs or tool access are missing, stop and request them from the accountant. See [example](examples/example.md) and [checks](tests/cases.md).
