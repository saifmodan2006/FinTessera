# Accounting review packet for 0.10

Use the synthetic fixtures to recalculate the amounts below and compare them with the persisted journal verification and dated subledger. The policies and reviewer conclusions await independent professional review.

| Case | Expected result in the fixture |
| --- | --- |
| Equipment at ₹120,000, five-year life and ₹12,000 residual | First full year depreciation ₹21,600. Carrying value ₹98,400. |
| A ₹90,000 disposal after first-year depreciation | Clear acquisition cost and accumulated depreciation, and recognize a ₹8,400 loss. A later approved reversal restores the carrying value. |
| Opening inventory of 10 units at ₹100, then 10 units at ₹140 | Moving-average cost ₹120. A five-unit issue records ₹600 COGS, leaving 15 units valued at ₹1,800. |
| Return two units from that issue | Restore ₹240 of original issue cost. A two-unit purchase return then removes ₹240 of stock and refunds ₹280, with a ₹40 variance credit. |
| Partial $40 settlement and net fees and refunds | Reconcile $39 to ₹3,198 at ₹82 per USD. The partial settlement posts ₹80 of realized gain. At ₹83 on the statement, the same $39 leaves a ₹39 INR residual. |
| An accounting case with a source, assignee and independent approver | Resolution changes the case and its history. A related journal requires a separate approved posting. |

Review partial-period day counts, residual values, the final reducing-balance charge and the rules for reversing later activity first. Review return-cost allocation, rounding, and source journal ties. Check the INR rate source and treatment of fees and reversals. The [prior review packet](ACCOUNTING-REVIEW-0.9.md) covers budgets, cash classification and advances.

Run the focused synthetic tests with `python -m pytest tests/test_fixed_assets.py tests/test_inventory.py tests/test_accounting_cases.py tests/test_foreign_bank.py`. The expanded PostgreSQL scenario runs through the actual API and checks separate approval and persisted journal readback. Record the tested version, expected amount, actual amount and governing policy in the [preview feedback form](https://github.com/saifmodan2006/FinTessera/issues/new?template=preview-feedback.yml). Independent security and statutory approval remain open.
