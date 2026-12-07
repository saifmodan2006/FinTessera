# Accounting workbooks

Use one plain worksheet with the exact headers below. Save as XLSX. Enter dates as Excel dates or ISO text, and format decimal amounts as text to retain the original precision. Test with synthetic data before using financial source files.

| Worksheet | Columns in order | Amount format |
| --- | --- | --- |
| Invoice | `number`, `party`, `direction`, `booked`, `due`, `currency`, `total` | INR decimal text such as `121.05` |
| Bank | `reference`, `booked`, `amount`, `memo` | Signed INR decimal text such as `-121.05` |
| Open-item statement | `invoice`, `outstanding_minor` | Integer INR paise such as `12105` |

An invoice `direction` is `purchase` or `sale`. Use `INR` for `currency`. The due date may be blank. In **Documents**, upload the invoice workbook and select **Prepare workbook drafts**. Each draft records the workbook fingerprint and row number. A bad row or duplicate rejects the batch. A separate approver reviews and posts each draft.

In **Bank reconciliation**, import a bank workbook. In **Invoices**, choose a statement XLSX and supply its counterparty, direction and cutoff date. The comparison is read-only. Both spreadsheet inputs and financial results are computed without a model.

API clients send the XLSX bytes with `Content-Type: application/vnd.openxmlformats-officedocument.spreadsheetml.sheet`. Use `POST /documents/invoice-workbook`, `POST /bank/import`, or `POST /invoices/reconcile-statement-workbook?direction=purchase&party=Example%20Supplier&as_of=2026-07-31`.

Authenticated exports are `GET /reports/aging.csv?direction=purchase&as_of=2026-07-31`, `GET /reports/journals.csv?start=2026-07-01&end=2026-07-31`, and `GET /reports/exceptions.csv`. A dated aging view also offers a CSV download. Journal exports label integer minor units and include verification links. A leading apostrophe protects spreadsheet formula-like source text. Input workbooks reject formula cells, external workbook links, macros, embedded files, and extra worksheets.

This toolkit uses standalone workbook imports and CSV exports suitable for Excel and LibreOffice.
