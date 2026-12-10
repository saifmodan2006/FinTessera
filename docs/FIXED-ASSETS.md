# Fixed asset accounting

Use **Fixed assets** to configure a category, register an asset, and review its dated carrying value. Select two unused chart codes from 1500 to 1799 for cost and accumulated depreciation. Choose separate depreciation expense, disposal loss, and disposal gain accounts. The category creates missing accounts with the required account types. Its control accounts accept journals only through the fixed asset workflow and reviewed reversals.

Register the acquisition and in-service dates, INR acquisition cost and residual value in paise, useful life, method, and initial location. Category and asset policies are saved with the original record. A preparer creates the capitalization draft and selects the funding account. An independent approver posts it through **Approvals**. The register distinguishes a registered asset from a capitalized asset.

## Depreciate and reconcile

Enter an as-of date to inspect the schedule and posted amount. The policy uses in-service anniversaries, an inclusive partial-period cutoff, actual days per service year, and half-even rounding to the paise. Straight-line allocates depreciable cost over the chosen life. Reducing balance applies the selected annual rate to opening carrying value, caps depreciation at the residual value, and allocates the remaining depreciable amount in the final service year. These are explicit preview accounting assumptions requiring professional review.

Prepare the difference between cumulative policy depreciation and posted depreciation. A repeated date with no amount due is rejected. The policy and journal lines are revalidated under the company's posting lock. A closed period cannot receive a posting. The **Ledger control balances** section compares the register with balances derived separately from posted ledger lines.

## Transfers and disposal

A location transfer records a dated audit entry within the company. A sale or retirement clears cost and accumulated depreciation, then records proceeds and the resulting gain or loss where applicable. Allocate depreciation through the removal date first. Reversals use the existing approval process and unwind the latest active asset journal in order. The as-of register retains the original disposal and its later reversal as separate events.

```sh
fintessera fixed-assets --through 2027-03-31
fintessera fixed-assets --asset-id ASSET_ID --through 2027-03-31
```

Readers can use `GET /assets?through=YYYY-MM-DD` and `GET /assets/{id}/schedule?through=YYYY-MM-DD`, the SDK's `fixedAssets` and `assetSchedule` methods, or MCP's `get_fixed_asset_report` and `get_asset_schedule` tools. Journal evidence includes a persisted verification endpoint for each action.

The synthetic fixture independently specifies ₹120,000 cost, ₹12,000 residual, five years of use, ₹21,600 first-year straight-line depreciation and ₹98,400 carrying value. The preview uses one immutable policy per registered asset. Prospective changes to estimates, revaluation, impairment, component depreciation and statutory rules remain outside this implementation. [IAS 16 background](https://www.ifrs.org/issued-standards/list-of-standards/ias-16-property-plant-and-equipment/)
