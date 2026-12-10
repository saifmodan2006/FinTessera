# Foreign-currency bank reconciliation

Open **Foreign bank** and select dates for statement rows and posted cash journals. An approver records immutable exchange rates under **Foreign invoices**. Import normalized JSON statement rows with a unique reference, booking date, currency, debit or credit direction and a positive decimal amount. Each row keeps its original amount and precision, date-specific INR conversion, source rate and statement digest. The importer rejects conflicting references, missing rates and new rows in a closed period.

```json
[{"reference":"FX-PAYOUT-01","booked":"2026-07-09","currency":"USD","direction":"credit","amount":"39.00"}]
```

Post the related foreign invoice settlement using independent approval. Its cash line uses the settlement day's rate, and any realized gain or loss is measured against the released invoice carrying amount. Add a separately approved bank fee or standalone supplier or customer refund from the foreign bank workspace. Choose an eligible operating expense or sales account for the offset. Use a credit or invoice workflow for invoice-linked adjustments.

Select up to three statement rows and three posted cash journals in the same original currency. Enable mixed amounts for a group with opposing receipts and charges. Compare the original-currency and INR residuals before confirming. Both must be zero. A review can identify a nonzero residual without changing the books. Confirmation holds exclusive claims on the selected rows and journals. Release the batch with a reason before posting a reviewed correction. The released batch retains its conversion evidence.

The synthetic case uses a partial $40 customer settlement, a $2 fee and a $1 refund. At ₹82 per dollar the net is $39 and ₹3,198. A second statement row at ₹83 leaves ₹39 of INR residual despite an exact USD total. The trade invoice retains $60 outstanding, and its partial settlement records ₹80 in realized gain.

The read endpoint is `GET /bank/foreign?start=YYYY-MM-DD&end=YYYY-MM-DD`. The read-only MCP capability is `get_foreign_bank_activity`. The preview supports normalized statement input and approved existing rates. Provider-specific bank formats, separate foreign bank GL accounts and auto-generated residual adjustments remain open.
