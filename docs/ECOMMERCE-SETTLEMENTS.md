# E-commerce settlement review

Open **Bank reconciliation**, paste a Stripe itemized payout CSV into **Stripe payout**, and choose **Review payout**. Export one automatic payout in INR. Include `automatic_payout_id`, `balance_transaction_id`, `currency`, `reporting_category`, `gross`, `fee` and `net`. Add `order_id`, `connected_account_id` and `withheld_tax` when relevant. A missing order reference appears in the review. The file is limited to 500 transactions and the server stores the verified report hash and selected accounting evidence upon reconciliation. [Stripe itemized payout documentation](https://docs.stripe.com/reports/payout-reconciliation#itemized-payout-reconciliation)

Import the bank statement independently. Post the related receipts, refunds and fees through FinTessera with separate preparation and approval. The approver matches the payout bank row and assigns already-posted gross and fee journals to each Stripe transaction. Receipts and deductions use distinct cash journals, and the total of all assigned amounts must agree with each journal's cash line. The existing bank controls enforce the permitted date span, an exact INR match and exclusive claims. A saved batch retains the report hash, per-transaction journal links and verified journal digests.

## Synthetic acceptance case

```csv
automatic_payout_id,balance_transaction_id,currency,reporting_category,gross,fee,net,order_id
po_example,txn_charge,inr,charge,10000,250,9750,order_example
po_example,txn_refund,inr,refund,-1000,0,-1000,
```

The payout is ₹8,750. The source has a ₹10,000 receipt, a ₹1,000 partial refund and a ₹250 processing fee. The test independently checks each approved cash journal before confirming. A ₹1 difference in the bank amount, swapped refund and fee journals, and reused balance transaction IDs all fail. Release a match with a reason before correcting the books. An approver can rematch the identical report, and the released batch remains available for review.

Use `GET /settlements/stripe/{payout_id}` or the read-only MCP tool `get_stripe_payout` to retrieve the saved match in the authorized company. The accompanying [Stripe payout review skill](../skills/stripe-payout-review/SKILL.md) compares that record with independent journal readback.

## Current limits

This workflow uses the documented Stripe itemized format and synthetic verification. It supports charges, refunds, disputes, dispute reversals and separately assigned fees within the existing three-journal match limit. The report presence check flags missing order references. Provider order ingestion, invoice and inventory matching, standalone fee categories, withholding, Stripe Connect, multi-currency payouts and native formats from other providers remain open. Independent professional review of the posting treatments remains open.
