---
name: advance-credit-review
description: Reconcile posted INR advances and credit notes with their control accounts and review remaining balances.
---

# Review advances and credit notes

Run `credit-register-review` through the workspace Agents screen or `run_accounting_check` with a credential scoped to `ledger:read`. Review the supplier and customer control totals and escalate discrepancies to an accountant.

For a dated register, call `get_credit_balances` with the required `as_of` date. Use each source journal ID and the application evidence to explain the amount consumed. Review the counterparty and the original invoice for each credit note. Prepare any corrections in the authenticated workspace for independent approval.

See the [example](examples/example.md) and [checks](tests/cases.md).
