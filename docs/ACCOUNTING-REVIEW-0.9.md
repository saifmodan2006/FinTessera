# FinTessera 0.9 accountant review packet

Use the disposable synthetic books and the shipped fixtures. The preview records financial values in INR paise. This packet identifies assertions for an independent accountant to recalculate and comment on.

## Cash flow statement

The starting journal debits operating bank and credits opening capital for 100,000 paise. July contains the following movements. Confirm the persisted records through their verification endpoints before checking the direct-method subtotals.

| Movement | Debit | Credit | Amount in paise | Expected treatment |
| --- | --- | --- | ---: | --- |
| Customer receipt | Operating bank | Sales revenue | 40,000 | Operating inflow |
| Bank fee | Operating expenses | Operating bank | 1,000 | Operating outflow |
| Equipment payment | Equipment | Operating bank | 20,000 | Investing outflow |
| Borrowing | Operating bank | Bank borrowing | 30,000 | Financing inflow |
| Bank transfer | Savings | Operating bank | 10,000 | Internal transfer with zero net movement |
| Customer refund | Sales revenue | Operating bank | 5,000 | Operating outflow |
| Reviewed refund reversal | Operating bank | Sales revenue | 5,000 | Operating inflow linked to the refund |
| Payment pending classification | Unclassified expenses | Operating bank | 3,000 | Reviewable unclassified outflow |
| Noncash invoice | Trade receivables | Sales revenue | 25,000 | No cash movement |

Expected closing cash is 146,000 paise. Operating is 39,000, investing is −20,000, financing is 30,000 and unclassified is −3,000. Applying a dated policy version that explicitly classifies the last payment as operating reduces operating to 36,000. Closing cash stays at 146,000. Review whether the synthetic categorization assumptions are appropriate for the intended reporting policy and whether the report adequately communicates unresolved classification.

## Budgets and forecast

In the July operating budget scenario, a revenue budget of 2,000,000 paise compares to 1,850,000 posted actuals and yields −150,000. Expenses of 645,000 against 600,000 yield 45,000. Review the sign conventions and the treatment of omitted budget lines. The accounting service returns the corresponding prior-year period separately.

The forecast starts at 2,950,000 posted paise. One 20,000-paise customer invoice and one 3,000-paise supplier invoice yield 2,967,000 under the base assumptions. At a 75% collection assumption, projected closing cash is 2,962,000. Review the assumptions for overdue and undated invoices, invoice timing and currency treatment independently of the posted balance.

## Close and corrections

Confirm that a scheduled previous-month close spanning the March 2028 boundary selects 1–29 February in the configured company timezone. The preparer can read the packet and explain exceptions. A separate approver must review the saved evidence. Compare the stored fingerprint before and after a relevant journal change. Review the original and reversal as separate entries with intact links to their respective approvals and readbacks.

## Outstanding professional questions

- Review cash-equivalent selection, treatment of financing and investing cash flows, and mixed cash and noncash source data.
- Review advances, credit applications, refunds and historical statement cutoffs against independently specified examples.
- Verify date-bound exchange-rate evidence and the presentation of realized foreign-currency differences.
- Review jurisdiction-specific GST, TDS, MSME and payroll requirements before using any statutory result operationally. No reviewed statutory rule pack ships in this preview.

Record the reviewer, fixture or recreated book, observed amounts, expected treatment, and any discrepancy. Supporting artifacts include the [financial planning guide](FINANCIAL-PLANNING.md), [cash flow specification](CASH-FLOW.md), [month-end procedure](MONTH-END-PREPARATION.md) and [separate advance and credit review](https://github.com/saifmodan2006/FinTessera/issues/24).
