---
name: fixed-asset-review
description: Reconcile the dated fixed asset register and depreciation evidence to posted company journals.
---

Use a company-bound ledger reader. Confirm the company and exact cutoff. Call `get_fixed_asset_report` for posted carrying values and control differences. Inspect an asset with `get_asset_schedule` and verify an applicable capitalization, depreciation or disposal journal using `verify_posted_voucher`.

Report cost, accumulated depreciation, carrying value, pending depreciation, and unresolved controls in INR paise. Distinguish planned depreciation from posted activity. If the report exceeds its evidence limit or a discrepancy remains, flag it for a preparer. Approval, posting and reversals use the separate workspace workflow.

[Example](examples/example.md) · [Verification](tests/cases.md)
