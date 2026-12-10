# Direct-method cash flow

Open **Cash flow** in the workspace. A preparer selects the asset accounts that the company treats as cash or cash equivalents and creates a classification policy. Use an account code to classify a counter-account consistently. Use an original journal ID to classify one cash transaction. Enter `operating`, `investing` or `financing`. Save a new version when rules change and choose the version when running a report.

Reports use posted INR journals and integer paise. Opening cash comes from activity before the start date. Closing cash comes from an independent sum of the selected accounts through the end date. The report reconciles opening cash plus classified and unclassified movement to closing cash. Each contribution links to the persisted journal verification. Cash-only transfers appear as evidence with zero net movement. Noncash journals contribute zero. Reversals inherit the original journal override when one exists.

A recorded receipt, refund or bank fee follows the selected accounts and rules. An INR journal settling a foreign invoice uses its posted base-currency cash amount. Use an explicit journal classification when the counter-accounts include different activities. Opposing cash movements combined with external lines, such as a bundled transfer and fee, require review. They appear in the unclassified group with their net cash movement. Review the underlying evidence before using the activity subtotals.

```sh
fintessera cash-flow --start 2026-07-01 --end 2026-07-31 --policy-version 1
```

The reporting endpoint is `GET /reports/cash-flow` with `start`, `end` and optional `policy_version`. Omitting the version uses the latest policy. The JavaScript SDK provides `cashFlow(start, end, policyVersion)`. MCP provides the read-only `get_cash_flow` tool. The preparer-only endpoint `PUT /reports/cash-flow/policies` accepts the latest `expected_version` and a `rules` object. Use `GET /reports/cash-flow/policies` to retrieve the policy history.

The preview limits the reporting window to 366 days and rejects queries that exceed 10,000 evidence lines, including opening cash lines. Indirect reporting, audited classifications and comparative financial statements remain outside this module.
