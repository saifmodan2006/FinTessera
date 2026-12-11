---
name: stripe-payout-review
description: Review recorded Stripe payout evidence and compare original transactions to cleared bank and verified journal amounts.
---

Use a company-bound ledger reader and request the exact Stripe payout ID. Call `get_stripe_payout` and report its status. For a saved match, compare the settlement's expected INR paise, recorded bank and cash-journal totals. List the original Stripe transaction IDs, fees, refunds, missing order references, and linked journal IDs. Use `verify_posted_voucher` for independent journal readback and compare the returned digest with the recorded evidence.

For an unrecorded payout, request the verified CSV workflow in the banking workspace. A released match is prior evidence and requires review before selecting new journals. This skill reads evidence only and has no posting or payment permissions.

[Example](examples/example.md) · [Verification](tests/cases.md)
