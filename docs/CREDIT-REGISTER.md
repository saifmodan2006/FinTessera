# Advances and credit notes

In **Invoices**, open **Advances and credit notes**. Clear the balance date to prepare a new draft. A separate approver reviews and posts the draft in **Approvals**. The register includes posted sources and their balances through the selected date. **Applied** on the invoice list includes both payments and credit applications.

| Event | Supplier debit / credit | Customer debit / credit |
| --- | --- | --- |
| Recognize advance | 1200 / 1000 | 1000 / 2100 |
| Recognize credit note | 1200 / 5000 | 4000 / 2100 |
| Apply available balance to invoice | 2000 / 1200 | 2100 / 1100 |
| Refund unused advance | 1000 / 1200 | 2100 / 1000 |

This workflow uses INR and the designated asset and liability control accounts. A credit note applies only to its original invoice. An advance can apply to eligible open invoices for the same counterparty and direction. Posting rechecks the remaining credit, the open invoice amount and the financial period while holding the workspace write lock. Refunds use the unused portion of an advance. To reverse a source with active uses, reverse the applications or refunds first.

API clients can read `GET /credits?through=YYYY-MM-DD&direction=purchase` and draft activity through `POST /credits/advances`, `POST /credits/notes`, `POST /credits/{id}/apply` and `POST /credits/{id}/refund`. Monetary input uses integer paise. The MCP tool `get_credit_balances` takes an `as_of` date and optional direction. The `credit-register-review` executable check compares the two control accounts against the posted register without a model call.

This developer preview covers single-currency advances and credit notes. Debit notes, statutory GST treatment and foreign-currency credits are outside the current workflow. Have a qualified accountant review applicable tax treatment and the chart of accounts before using this workflow with live books.
