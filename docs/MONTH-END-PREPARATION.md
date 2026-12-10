# Dated month-end preparation

In **Workflows**, start a new definition and add **Prepare dated close packet** for the selected month. The workspace adds the independent review step. Save the version and start it manually or set a recurring interval with the saved dates or a period rule.

Open the prepared execution and select **Inspect close package** to see the period result, categorized exception counts and items that need manual review. **Download close package** exports the saved evidence and review status as JSON. Use `GET /workflow-runs/{id}/close-package` to retrieve the same package through the API.

The package includes a cutoff trial balance and balance sheet, calendar-month profit and loss, payable and receivable aging, unapplied INR credits, foreign invoice carrying amounts, unresolved document intake, bank reconciliation status, and posted journal integrity. Bank reconciliation status reflects matches recorded when the package is prepared. The fingerprint covers eligible accounting data and detected changes in these inputs. A later-period journal alone leaves the original fingerprint current. A changed packet stays downloadable as outdated, with approval blocked until a new preparation run is reviewed.

The workflow records an independent review and its fingerprint. It does not close the accounting period or post entries. Supplier and customer statement collection, purchase matching, source completeness, adjustments, and tax treatment remain explicit review tasks.

## Supporting evidence

Add an optional `evidence` object to the `month_end_packet` node or paste the same object in the workspace's supporting evidence field. A workflow with supporting inputs exports the version 2 packet. Existing workflows and their saved fingerprints keep the version 1 format.

| Input array | Record format | Check |
| --- | --- | --- |
| `expected_invoices` | `direction`, `party`, `number`, `booked` | Find the posted journal for each expected invoice. |
| `statements` | Normalized [counterparty statements](STATEMENT-RECONCILIATION.md) | Compare supplier and customer open items at the close date. |
| `purchases` | Normalized [purchase records](THREE-WAY-MATCH.md) | Compare orders, receipts and invoice lines supplied for this period. |
| `adjustments` | `reference`, `explanation`, and a journal `proposal` | Export an exact simulation or a validation finding for independent review. |

The packet flags scans with the same extracted number, date and total for investigation. These may be different suppliers' documents. The supplied invoice manifest defines the scope of the completeness check. Select **Prepare adjustment draft** to send a valid simulation to the existing approval queue. Posting rechecks the original close snapshot and requires independent approval. A draft with stale evidence must be prepared again from a fresh packet and a new reference.
## Schedule a close

Save a close workflow with the packet node followed by independent review. Select a recurring interval and a period in **Saved versions**. A schedule can resolve the previous or current calendar month, the last fiscal period recorded in the books, the company reporting window or a custom range of up to 366 days. **Saved workflow dates** keeps the fixed definition. Dynamic selection uses a close definition without provided dated supporting evidence, so a prior month's statements and proposed adjustments cannot roll forward into a new packet.

The database operator sets the organization default and can override it by company.

```sh
fintessera organization timezone ORGANIZATION_ID Asia/Kolkata
fintessera company-calendar WORKSPACE_ID --timezone Asia/Kolkata --start 2026-04-01 --end 2026-06-30
```

Each admitted run keeps its effective window and workflow version. Delayed polling uses the current time and coalesces missed ticks, with at most one scheduled dynamic close for the same company, workflow version and dates. Another active review prevents an overlapping run. The workspace displays calendar and execution errors alongside the schedule. A separate approver reviews the packet through the existing workflow. A historical read may inspect a closed period. Journal adjustments still require the normal open-period checks and independent approval.
