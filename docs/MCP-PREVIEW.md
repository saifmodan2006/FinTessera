# FinTessera stdio MCP developer preview

Install the wheel and its pinned dependencies in an isolated Python 3.12 environment. Run fintessera mcp over stdio. The client must supply the absolute database URL or path and a tenant-scoped credential through environment configuration. The example JSON uses only public synthetic demo values.

The default catalog is read-only. To opt in to preparation, have the database operator issue a dedicated accountant credential with fintessera member draft-api WORKSPACE USER, and set FINTESSERA_MCP_ALLOW_DRAFTS=1 in the server environment. This adds one tool that simulates the journal and saves a pending draft. A separate authorized approver uses the workspace to review and post it. There is no MCP posting path.

The automated tests verify stdio and authenticated loopback Streamable HTTP with the official Python SDK. The public MCP Registry entry uses a separate synthetic demo container. [Registry installation](REGISTRY-DISTRIBUTION.md)

## Default tool catalog for v0.5.0

| Purpose | Tools |
| --- | --- |
| Accounting checks | `list_accounting_checks`, `list_accounting_check_skills`, `run_accounting_check` |
| Company and ledger | `list_companies`, `get_chart_of_accounts`, `get_ledger`, `get_trial_balance` |
| Evidence | `get_report_evidence`, `get_evidence_graph`, `verify_posted_voucher` |
| Invoices and exceptions | `list_posted_invoices`, `list_exceptions` |
| Simulation and currency | `simulate_transaction`, `quote_foreign_amount` |
| Workflows | `list_workflow_runs`, `list_workflow_schedules` |
| Connector discovery | `list_connector_capabilities`, `inspect_connector` |

`run_accounting_check` runs deterministic reads under the credential's tenant. `get_report_evidence` returns a bounded contribution list that links to posted-journal traces. `prepare_journal_draft` appears only with the separately scoped preparer credential and explicit opt-in described above.

The development branch adds `get_invoice_aging` with an explicit reporting date and direction, and `compare_purchase_documents` for normalized purchase orders, goods receipts and supplier invoices. Both use read-only workspace scope. [Aging guide](INVOICE-AGING.md) · [Three-way matching guide](THREE-WAY-MATCH.md)

`reconcile_counterparty_statement` compares a supplied INR open-item statement against historical posted invoice balances under the same read-only scope. [Statement reconciliation](STATEMENT-RECONCILIATION.md)

The 0.7.0 preview adds `get_credit_balances` and `verify_accounting_migration`, for 23 reader tools over stdio and the optional local Streamable HTTP endpoint. The HTTP transport requires a managed reader credential and exposes only the read catalog. [Credit register](CREDIT-REGISTER.md) · [Migration verification](MIGRATION-VERIFIER.md) · [HTTP setup](MCP-HTTP.md)

The 0.8.0 preview adds `get_close_package` with a workflow run UUID, for 24 reader tools. The tool returns the saved packet and recomputes whether its evidence is current. Use the authenticated accounting workspace for independent review and posting. [Close evidence](MONTH-END-PREPARATION.md)

The 0.9.0 preview adds `get_cash_flow`, `get_budget_variance` and `get_cash_forecast`, for 27 read-only tools. Operators can configure a separate OAuth-protected remote process for a compatible identity provider. The public MCP Registry entry starts a credential-free local synthetic demo. [Remote MCP setup](MCP-OAUTH.md)

The 0.10.0 preview has 32 read-only tools. It adds `get_fixed_asset_report`, `get_asset_schedule`, `get_inventory_valuation`, `list_accounting_cases` and `get_foreign_bank_activity`. Company authorizations govern the evidence these tools return. [Fixed assets](FIXED-ASSETS.md) · [Inventory](INVENTORY.md) · [Case review](ACCOUNTING-CASES.md) · [Foreign bank reconciliation](FOREIGN-BANK.md)

The 0.11.0 preview adds `get_stripe_payout`, bringing the default catalog to 33 read-only tools. It reads the caller's recorded Stripe match and journal evidence by payout ID. [Payout review](ECOMMERCE-SETTLEMENTS.md)
