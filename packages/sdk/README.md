# FinTessera JavaScript SDK

A dependency-free read and simulation client for Node.js 22 or later. Build a local tarball with npm pack from this directory. Install the tarball in your project. The public npm package has not been published.

```js
import { FinTessera } from "fintessera";

const books = new FinTessera({ token: process.env.FINTESSERA_TOKEN });
const balance = await books.trialBalance("2026-07-08");
console.log(balance.debits === balance.credits);
```

Amounts are integer INR minor units. The SDK supports a reader credential and exposes no approval or posting methods.
## Accounting assistant

Call planChecks with a request and review the returned steps. After review, call runChecks with the plan ID. getCheckRun retrieves the persisted result. Use assistantProviders to discover the providers registered by the workspace API.
