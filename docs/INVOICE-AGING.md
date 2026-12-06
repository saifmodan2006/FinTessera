# Payable and receivable aging

In the Invoices workspace, select Payables or Receivables and enter the aging date. The report shows open balances in INR by counterparty, sorted by outstanding amount. Enter a due date during document review or in the optional `due` field for structured and foreign invoice drafts. The report records a manually entered due date as reviewed invoice evidence. Existing invoices without that field appear under No due date.

Use a scoped workspace reader to request `GET /invoices/aging?direction=purchase&as_of=2026-07-12` or call `get_invoice_aging` over stdio MCP with the same direction and date. Use `sale` for receivables. The TypeScript SDK provides `invoiceAging(direction, asOf)`.

The report includes invoices posted on or before the cutoff and subtracts active payments through the same date. Reversals take effect on their posting date. An invoice due on the cutoff is current. The overdue buckets cover 1–30, 31–60, 61–90, and 91 or more calendar days. Amounts are integer paise. Foreign invoices use the remaining posted INR carrying value. Names that differ only by case are grouped together within the workspace.

The sum of bucket balances equals the report's outstanding total. Use invoice journals to reconcile the subledger to the trial balance. Opening balances or journals that did not originate from a posted invoice may also affect the control accounts. [Report evidence](MCP-PREVIEW.md)
