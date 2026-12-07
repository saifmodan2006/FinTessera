# Dated month-end preparation

In **Workflows**, start a new definition and add **Prepare dated close packet** for the selected month. The workspace adds the independent review step. Save the version and start it manually or set a recurring interval. Scheduled runs use the month stored in the saved version. Create a new version when the reporting month changes.

Open the prepared execution and select **Inspect close package** to see the period result, categorized exception counts and items that need manual review. **Download close package** exports the saved evidence and review status as JSON. Use `GET /workflow-runs/{id}/close-package` to retrieve the same package through the API.

The package includes a cutoff trial balance and balance sheet, calendar-month profit and loss, payable and receivable aging, unapplied INR credits, foreign invoice carrying amounts, unresolved document intake, bank reconciliation status, and posted journal integrity. Bank reconciliation status reflects matches recorded when the package is prepared. The fingerprint covers eligible accounting data and detected changes in these inputs. A later-period journal alone leaves the original fingerprint current. A changed packet stays downloadable as outdated, with approval blocked until a new preparation run is reviewed.

The workflow records an independent review and its fingerprint. It does not close the accounting period or post entries. Supplier and customer statement collection, purchase matching, source completeness, adjustments, and tax treatment remain explicit review tasks.
