# Accountant review packet for 0.11

| Synthetic source evidence | Expected accounting result |
| --- | --- |
| One ₹10,000 Stripe receipt, a ₹1,000 partial refund and a ₹250 fee | The three approved cash journals total ₹8,750 and match the independent ₹8,750 bank credit. Confirm the refund and processing-fee offsets and the chosen clearing-account policy with your accountant. The match itself leaves the trial balance unchanged. |
| Shopify order with ₹900 subtotal, ₹50 shipping, ₹50 tax and ₹100 reported discount | The supplied order total is ₹1,000 and is counted once across both line items. The linked posted ₹1,000 invoice ties exactly. Shipping, tax and discounts remain separate evidence for review. |
| Retail purchases and issues | Ten opening units worth ₹1,000 and ten purchased for ₹1,400 yield a ₹120 moving-average unit cost. Five issued units cost ₹600, leaving 15 worth ₹1,800. The scenario separately posts a ₹900 sale and ₹400 supplier bill. |
| Firm portfolio | A practice sees a missing-document case in a granted retail company and a close packet in a granted services company. Evidence in an ungranted or revoked company is unavailable to the practice session. |
| Historical GST serial check | The two published CBIC snapshots support a format check. Professional review is pending. |

Run `python -m pytest tests/test_stripe_settlements.py tests/test_shopify_orders.py tests/test_industry_packs.py tests/test_firm_tasks.py tests/test_statutory.py` and `python scripts/golden.py --expanded --preview --browser`. Review source files and persisted journal lines, period treatment, duplicate handling, and segregation between preparer and approver. The Google Drive fixtures verify document provenance and access handling using synthetic provider responses. Live provider, professional accounting and deployment security reviews remain open.
