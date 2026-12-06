# FinTessera JavaScript SDK

A dependency-free read and simulation client for Node.js 22 or later. Build a local tarball with npm pack from this directory. Install the tarball in your project. The public npm package has not been published.

```js
import { FinTessera } from "fintessera";

const books = new FinTessera({ token: process.env.FINTESSERA_TOKEN });
const balance = await books.trialBalance("2026-07-08");
console.log(balance.debits === balance.credits);
```

Amounts are integer INR minor units. The SDK supports a reader credential and exposes no approval or posting methods.

## Connector discovery and report evidence

The SDK on `main` adds `connectors()` to list adapter capabilities and their verification labels, and `reportEvidence(through)` to trace a trial balance to contributing journals. Build the SDK from `main` to use these methods.

```js
const connectors = await books.connectors();
const report = await books.reportEvidence("2026-07-08");
const contribution = report.contributions[0];
if (contribution) console.log(await books.evidence(contribution.journal));
```

The report always contains the full trial balance for the requested date. Check `truncated` before using its bounded list of journal contributions as a complete reconciliation.

## Accounting assistant

Call planChecks with a request and review the returned steps. After review, call runChecks with the plan ID. getCheckRun retrieves the persisted result. Use assistantProviders to discover the providers registered by the workspace API.
