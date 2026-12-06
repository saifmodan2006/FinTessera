# FinTessera 0.4 developer preview

In the workspace, open **Agents** and enter a request such as “Review the trial balance and outstanding customer payments.” Inspect the proposed checks, then select **Run approved checks**. Results come from authenticated workspace reads. Findings that need review appear in the run, which you can reopen from recent requests. Follow-up requests can pass the prior run ID. “Repeat” reuses its selected checks in deterministic mode.

The assistant operates through 13 specialized read checks. It can inspect draft intake and supplier or customer balances, review bank matching candidates, find exact bank duplicate candidates, run a close checklist, compare posted expenses, inspect foreign exposure, verify recent journals, review blocked workflows, and trace statements to posted journals. Check selection has a four-step limit. A proposal to review an invoice or journal leads to an accounting check. Draft preparation and posting still use their existing workspace flows and separate accounting roles.

Expense comparison uses the latest month with postings through its most recent posting date and the previous full month. Bank duplicate review scans the latest 200 rows and groups equal dates, signed amounts, and normalized descriptions as candidates. Report evidence returns complete account balances and up to 100 contributing account and journal pairs. Each contribution can be traced through the journal's evidence endpoint.

## Providers

Deterministic planning is the default. To enable an inference provider, configure its model on the API host.

| Provider | Model setting | API authentication |
| --- | --- | --- |
| OpenAI | FINTESSERA_OPENAI_MODEL | OPENAI_API_KEY |
| Anthropic | FINTESSERA_ANTHROPIC_MODEL | ANTHROPIC_API_KEY |
| Gemini | FINTESSERA_GEMINI_MODEL | GEMINI_API_KEY |
| Ollama | FINTESSERA_OLLAMA_MODEL | Local endpoint |
| OpenAI-compatible | FINTESSERA_COMPATIBLE_MODEL | FINTESSERA_COMPATIBLE_API_KEY when required |

The server chooses models and endpoint URLs. Set FINTESSERA_OLLAMA_ENDPOINT when the daemon uses a different address than http://127.0.0.1:11434/api/chat. In Docker Desktop, a loopback-published host Ollama can be reached using http://host.docker.internal:11434/api/chat. Set FINTESSERA_COMPATIBLE_ENDPOINT to the full HTTPS chat-completions URL. FINTESSERA_PROVIDER_TIMEOUT defaults to 20 seconds and accepts values from 1 to 60. The process handles up to two concurrent provider requests.

For a credential-free compatible server in the same network namespace, set FINTESSERA_COMPATIBLE_ALLOW_LOOPBACK to 1 and configure a literal loopback HTTP endpoint. Compatible endpoints that use an API key require HTTPS.

Provider-backed planning is limited to synthetic workspaces and requires explicit consent on each request. Use synthetic prompts. The external request contains the prompt, public check descriptions, and prior check identifiers when supplied. Accounting results, source documents and workspace credentials stay in the accounting service. Only a validated native tool call can select checks. Malformed replies, timeouts and provider failures fall back to deterministic planning with a recorded reason. Provider-supplied token counts are shown when present.

The adapters for OpenAI, Anthropic, Gemini, and configurable endpoints have HTTP contract coverage. Compare the recorded provider and any fallback on each run when assessing live behavior.

## CLI, MCP and evaluation

    fintessera assistant providers
    fintessera assistant plan "Review the trial balance and outstanding customer payments"
    fintessera assistant execute <run-id>
    fintessera assistant history

The [JavaScript SDK](../packages/sdk/README.md) exposes the same plan and execution calls. MCP clients can discover and run deterministic checks with list_accounting_checks and run_accounting_check, and read statement evidence with get_report_evidence. The default gateway exposes 16 read tools. The optional draft credential keeps approval and execution in the existing accounting controls.

Use **Run accounting check** in the workflow editor to schedule a catalogued check or combine it with other workflow steps. The posted journal and report evidence template runs both checks, stores their checkpoint results, and then pauses for independent review.

Use the synthetic scenario set for repeatable comparison. Without an origin, the evaluator seeds a fresh local database for every invocation.

    python scripts/bench_assistant.py --output dist/assistant-deterministic-0.4.0.json
    python scripts/bench_assistant.py --provider ollama --output dist/assistant-ollama-0.4.0.json

The benchmark compares the selected agents and terminal status to checked-in expectations. Provider runs count a deterministic fallback as a failed provider scenario.

## FX settlement

Record an approved rate for the actual payment date and prepare an allocation from the posted invoice. The payment uses original currency minor units with the currency's registered precision. FinTessera applies half-even rounding to the cumulative original allocation against the invoice's INR carrying amount. It calculates INR cash at the payment rate and puts the difference in a realized gain or loss account. The payment proposal routes through the normal separate approver. A competing allocation can make the approved draft stale and require preparation again. A reversal restores the invoice balance and preserves both journals in the evidence graph.

Existing INR allocations remain readable. Reverse active legacy INR allocations on an invoice before switching it to original-currency settlements. The preview covers realized gains and losses. Period-end remeasurement, reporting-currency statements and foreign bank reconciliation remain open.

## ERPNext

The connector lists one configured company, up to 100 submitted non-return INR sales invoices, and up to 100 active general-ledger entries for an INR company. Configure FINTESSERA_ERPNEXT_ORIGIN, FINTESSERA_ERPNEXT_KEY, FINTESSERA_ERPNEXT_SECRET and FINTESSERA_ERPNEXT_COMPANY. Use separate read credentials. The CLI exposes erpnext-companies, erpnext-invoices and erpnext-ledger. ERPNext writes are outside the adapter's scope. [Frappe REST API](https://docs.frappe.io/framework/user/en/api/rest) · [ERPNext GL Entry schema](https://raw.githubusercontent.com/frappe/erpnext/version-16/erpnext/accounts/doctype/gl_entry/gl_entry.json)

TallyPrime remains an offline, company-scoped XML import tested with synthetic fixtures. See [the feature matrix](FEATURE-MATRIX.md) for the broader integration and product scope.
