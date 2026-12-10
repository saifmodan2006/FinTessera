---
name: cash-flow-verification
description: Reconcile direct-method cash flow to posted INR journal evidence and identify unclassified movements.
---

Use for a requested company, date range and classification policy version. Confirm the authorized company through `list_companies` and call `get_cash_flow` with a ledger reader. If the policy or dates are unavailable, request those inputs before reporting.

Add opening cash, the three activity totals and the unclassified amount. Compare the sum with closing cash. Inspect the journal behind a material movement or exception using `verify_posted_voucher`. Cash-only transfers have zero net effect. Return the policy version, opening and closing cash, movement totals, and exceptions with links. Escalate ambiguous classifications to a preparer. Leave journals and policy versions untouched.

[Example](examples/example.md) · [Verification](tests/cases.md)
