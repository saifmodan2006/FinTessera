# Grouped bank reconciliation

In **Bank reconciliation**, select a transaction and choose **Find grouped matches**. The search compares up to three statement records with up to three posted cash journals. Amounts must have the same sign, and the earliest and latest dates can be at most three calendar days apart. The results show source references, dates, amounts, residual differences, and tied rankings.

An approver can confirm a proposal with equal totals after checking the source records. The search accepts an optional tolerance of up to 100 paise for displaying near matches. Confirmation requires a zero residual. A confirmation records the evidence and prevents reuse of every included transaction and journal across the matching routes. An approver can release the match with a reason. Release preserves the original evidence and makes the records available for review again. Release an active batch before reversing one of its journals.

The deterministic search considers up to 20 neighboring statement records and 20 eligible cash journals. It ranks by absolute residual, date span, and group size. Ties require manual review. The response indicates when candidate or result limits truncate the search.

An approver can also release an older exact match or two-journal match through the selected bank transaction. Once a cash journal is reversed, it is excluded from new suggestions across all matching routes.

| Operation | Authenticated API |
| --- | --- |
| Propose matches | `GET /bank/reconciliation-proposals?reference=example&tolerance_minor=0` |
| Confirm exact total | `POST /bank/match-batches` with `bank_references` and `journal_ids` |
| Inspect evidence | `GET /bank/match-batches/{id}` |
| Release match | `POST /bank/match-batches/{id}/release` with `reason` |

This developer preview compares posted INR cash. Review mixed-sign netting, unmatched fees, and foreign-currency differences with an accountant before closing the period.
