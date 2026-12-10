---
name: inventory-valuation-review
description: Verify posted moving-average inventory quantities, stock values and cost-of-goods-sold evidence.
---

Confirm company, valuation date and optional SKU. Call `get_inventory_valuation` with an authorized ledger reader. Use each product's quantity precision and INR paise amounts. Check warehouse totals and reconcile recorded value against the independently observed ledger balance.

Use `verify_posted_voucher` on material issues and returns. Confirm issue cost, the original journal referenced by each return, and the resulting historical balance. Report unresolved differences for review. Use the workspace approval process for adjustments.

[Example](examples/example.md) · [Verification](tests/cases.md)
