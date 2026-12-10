---
name: cash-forecast-review
description: Explain projected cash from posted open invoices under explicit collection and payment assumptions.
---

Use for an authorized company, as-of date and horizon. Confirm the company through `list_companies`. Call `get_cash_forecast` under a read credential. Use the same date, horizon and cash account policy across any scenarios being compared.

State posted opening cash separately from modeled receipts, payments and closing cash. Include collection percentages, date assumptions and out-of-horizon amounts. Use the journal verification tool for material invoice evidence. If there is no cash policy or an invoice has no due date, identify the missing policy or date assumption. Do not describe a projected value as a posted result or initiate payments.

[Example](examples/example.md) · [Verification](tests/cases.md)
