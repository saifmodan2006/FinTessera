# Grouped bank reconciliation

In **Bank reconciliation**, select a transaction and choose **Find grouped matches**. The search compares up to three statement records with up to three posted cash journals. The default date window is three calendar days. Set a window from zero to fourteen days, or enable **Include mixed-sign settlements** when the records include posted fees or refunds. The results show source references, dates, amounts, residual differences, and tied rankings.

An approver can confirm a proposal with equal, nonzero net totals after checking the source records. The search accepts an optional tolerance of up to 50,000 paise for displaying near matches. Confirmation requires a zero residual. A confirmation records the evidence, chosen window and mixed-sign permission, and prevents reuse of every included transaction and journal across the matching routes. An approver can release the match with a reason. Release preserves the original evidence and makes the records available for review again. Release an active batch before reversing one of its journals.

The deterministic search considers up to 20 neighboring statement records and 20 eligible cash journals. It ranks by absolute residual, date span, and group size. Ties require manual review. The response indicates when candidate or result limits truncate the search.

An approver can also release an older exact match or two-journal match through the selected bank transaction. Once a cash journal is reversed, it is excluded from new suggestions across all matching routes.

| Operation | Authenticated API |
| --- | --- |
| Propose matches | `GET /bank/reconciliation-proposals?reference=example&tolerance_minor=0&date_window_days=3&allow_mixed_sign=false` |
| Confirm exact total | `POST /bank/match-batches` with `bank_references`, `journal_ids`, and optional `date_window_days` and `allow_mixed_sign` |
| Inspect evidence | `GET /bank/match-batches/{id}` |
| Release match | `POST /bank/match-batches/{id}/release` with `reason` |

This developer preview compares posted INR cash. It links complete rows and journals. Unposted fees, partial allocations, and foreign-currency bank amounts still require a separate review.
