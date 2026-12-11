# Feature matrix

## 0.11.0 developer preview

| Surface | Working in this preview | Remaining |
| --- | --- | --- |
| E-commerce | Itemized Stripe INR settlement reconciliation and Shopify INR order-to-invoice review | Automatic transaction-to-order and inventory linkage, live provider verification, and more gateway and marketplace formats |
| Industry workflows | Company-scoped firm task summaries and importable firm and retail close workflows | Client reminders, daily retail ingestion and additional industry packs |
| Cloud intake | Google Picker with short-lived selected-file OAuth and versioned provenance, verified using HTTP fixtures | Live authorized Picker verification, folder sync and additional cloud providers |
| Statutory evidence | Two dated GST invoice serial snapshots with source pins, schemas and review status | Current law review, serial uniqueness, broader statutory rules and payroll preparation |
| Integrations | Read-only Stripe MCP tool and native n8n asset, inventory, case and Stripe reads | Additional directories, native Excel and VS Code extensions, and authorized populated ERPNext verification |

## 0.10.0 developer preview

| Surface | Working in this preview | Remaining |
| --- | --- | --- |
| Fixed assets | Immutable asset policy, straight-line and reducing-balance schedules, capitalization, transfers, disposal, retirement and ledger reconciliation | Prospective estimate changes, impairment, revaluation, professional policy approval |
| Inventory | Moving average by company and SKU, warehouse quantities, partial returns, and approved COGS and adjustments | FIFO, lot tracking, and separate warehouse cost pools |
| Accounting cases | Versioned assignment, evidence, independent resolution, reopening and extraction from current close packets | Automated routing rules and notification delivery |
| Foreign bank | Normalized statements, exact original and INR matching, separate fees and refunds, residual review and exclusive claims | Provider-native imports, separate foreign bank GL accounts and automated residual adjustment |
| Month-end | Includes configured fixed assets, inventory and direct cash-flow checks | Hosted collection, additional automated evidence ingestion and policy review |

## 0.9.0 developer preview

| Surface | Working in the preview | Remaining |
| --- | --- | --- |
| Organization and identity | Managed company portfolios, explicit read grants, delegated grant administration, expiring invitations, optional company-bound OIDC | Delegated onboarding, broader service identity management, organizational lifecycle and production deployment review |
| MCP | 27 readers over stdio, managed loopback HTTP and optional OAuth-protected TLS. Live Keycloak token verification with official Python SDK and MCP Inspector | Automatic OAuth onboarding across clients, deployment-specific compatibility |
| Close operations | Recurring calendar, fiscal, reporting and custom windows, pause and resume, durable period evidence and independent review | Exception assignment, integrated cloud intake, asset and inventory checks |
| Reporting and planning | Direct-method INR cash flow, versioned account budgets, posted variances and invoice-based forecast scenarios | Indirect cash flow, consolidated reporting and extensions for planned non-invoice cash |
| Extensions | Native n8n 0.3.0 cash flow, budget and existing close operations | Native Excel and VS Code apps, wider client and registry distribution |

## Earlier preview baseline

| Surface | Working in the preview | Remaining |
| --- | --- | --- |
| Ledger | INR chart, double-entry journals, opening balances, period enforcement, reversals, trial balance, balance sheet totals, cumulative profit and loss | Multi-currency, inventory, assets, cash flow, aging and richer subledgers |
| Documents | Strict invoice JSON and one-page metadata PDF, field evidence and deduplication | OCR, arbitrary PDF formats, line-level invoice terms and reviewed tax adjustments |
| Reconciliation | Bank CSV, duplicate checks, exact suggestions and human confirmation | OFX, partial/grouped allocations and full three-way matching |
| GST | Normalized GSTR-2B comparison, duplicate and discrepancy review | Native statement parsing, eligibility, GST/TDS rules and filing |
| Execution | Persistent local proposal, approval, posting, cancellation and readback | General scheduler, typed workflow builder, job retries and external posting |
| Automation | Three read-only deterministic agent profiles and four executable skill playbooks | Provider routing, marketplace installation, remote approvals and additional skills |
| Integrations | Built-in ledger, CSV and ERPNext sales invoice read adapter | Live ERPNext verification and other named providers |
| MCP | Official SDK stdio with six read-only tools | Streamable HTTP, third-party MCP discovery and external write tools |
| Deployment | Local and Docker packaging, CI workflow definition | Published packages, registry entries and production hardening |
## FinTessera 0.2 additions

| Surface | Verified implementation | Remaining |
| --- | --- | --- |
| Intake | Standard text PDFs, multipage evidence, local English OCR on raster files, explicit corrections | Broader document layouts, native Excel, low-quality scan evaluation, full source viewer |
| Subledger | INR invoice balances, partial allocations and controlled reversals | Due dates and aging, advances, currencies, inventory, assets, budget and cost centers |
| Bank | Single-feed XML OFX, exact one- or two-journal cash matching | Full bank statement PDFs, SGML and more complex allocation patterns |
| Workflow | Versioned ordered nodes, manual advancement, durable review checkpoints, cancellation and history | Scheduling, branching, automation triggers and external write recovery |
| Evidence | Account-level before/after simulation, journal evidence graph, operations inbox | Report-to-source graph across external systems and migration tooling |
| Automation | Six deterministic agents, eight portable skills, 11 read-only MCP tools | Model providers, marketplace, broader compliance, client-specific MCP testing |
| Integrations | Fixture-tested TallyPrime XML ledger export and ERPNext invoice reads | Authorized live instances and other connector families |
## FinTessera 0.3 developer preview

| Surface | Implemented | Open work |
| --- | --- | --- |
| Identity | Operator-enrolled workspace users, scrypt passwords, expiring and revoked browser sessions, scoped API credentials | SSO, email lifecycle, organization administration and database row security |
| Processing | Nonroot offline parser container and documented XLSX bank intake | Antivirus, outside security assessment, source coordinates and broad OCR evaluation |
| FX | Five supported foreign invoice currencies, immutable dated rates, half-even conversion, posted INR evidence | Foreign settlements, rate valuation journals, currency-specific reports and realized or unrealized gains |
| Workflows | Interval triggers, restart-safe admission and checkpoints, forward branching, separate human review | Event triggers, parallel execution, loops, generalized workflow nodes and external write recovery |
| MCP | 13 reader tools and one separately scoped, opt-in draft tool | Remote transport, client-specific verification, in-gateway approval and posting |
| Automation | Eight deterministic agents, 12 portable skills, fingerprinted local install | Provider-backed tools, remote skills and dependency resolution |
| Connectors | Internal ledger and bank CSV/OFX/XLSX, TallyPrime XML export and ERPNext fixture contracts | Authorized live tests and other named connectors |
| Release | Local developer artifacts, docs site, CI candidate workflow and release checklist | Verified public owner, deployment environments, credentials and publication |

## FinTessera 0.4 developer preview

| Surface | Implemented | Open work |
| --- | --- | --- |
| Assistant | Consent-gated provider tool selection for synthetic prompts, validated deterministic fallback, saved and owner-scoped plans, actual accounting reads and review escalation | Private-workspace provider mode, model-authored drafts, document upload from chat, broader intent and date scoping, event-driven multi-agent workflows |
| Accounting checks | 13 executable read checks, 15 portable skills and synthetic plan evaluations | Payroll, inventory, fixed assets, budgets, forecasting, statutory packs and registry dependency management |
| FX | Dated original-currency partial settlements, INR carrying-basis release, realized FX and reversal evidence | Unrealized adjustment, reporting currency, foreign bank reconciliation |
| Evidence and MCP | Account-to-journal contributions, 16 default stdio readers, existing optional draft tool | External source lineage, purpose-built client installs, registry publication |
| Workflows | Catalogued accounting check nodes in manual and scheduled definitions, evidence-review template with a human checkpoint | Event triggers, version diffs, arbitrary skill execution and additional branching |
| Integrations | ERPNext company, submitted sales invoice and GL read contracts, TallyPrime XML fixtures, local CSV/OFX/XLSX | ERP product production verification, connector writes and additional authorized provider accounts |
| Release | Local source and distribution packaging | Ownership and credentials for public registries, external security and accounting review |

## FinTessera 0.5 developer preview

| Surface | Implemented | Open work |
| --- | --- | --- |
| Planning | Capability-scoped selection, bounded local dependency repair, original selection telemetry, restricted intent checks, deterministic fallback and a frozen holdout evaluated with a local model | Additional model evaluation, date and document selection, approval-bound mutations |
| Skills and MCP | 17 portable skills, fingerprint-pinned install and removal, package checks, 18 default MCP read tools, six client configuration formats | Cross-bundle dependency resolution, arbitrary upstream skill imports and manual client-app smoke tests |
| Workflow portability | Digest-checked export and preparer-authorized import with the existing independent review checkpoint | Cross-connector mapping and scheduled workflow migration |
| Connectors | ERPNext sandbox-verified company, account and empty invoice and ledger reads, fixture-tested populated invoice and ledger normalization and successful exact invoice readback, TallyPrime XML fixtures, local CSV/OFX/XLSX | Populated live ERPNext reads, licensed TallyPrime and authorized cloud connector accounts |
| Release | Public GitHub prerelease, installable release artifacts and hosted documentation | Registry distribution, production review and statutory certification |

## Invoice aging development

Posted purchase and sales invoices can carry a due date. The web workspace, authenticated API, SDK, and stdio MCP expose dated payable and receivable aging. The workspace, API, and stdio MCP compare normalized INR open-item statements to dated posted invoice balances. The development branch adds INR supplier and customer advances, credit notes tied to the original invoice, and an executable control-account check. [Aging guide](INVOICE-AGING.md) · [Statement reconciliation](STATEMENT-RECONCILIATION.md) · [Credit register](CREDIT-REGISTER.md)

The development spreadsheet toolkit imports invoice, bank, and open-item statement workbooks and exports aging, journal lines, and exceptions as CSV. [Accounting workbooks](ACCOUNTING-WORKBOOKS.md)

The development API and stdio MCP compare normalized purchase orders, receipts, and supplier invoices, including multiple receiving documents for one PO line. Native document extraction and automatic purchasing-system synchronization remain open. [Three-way matching guide](THREE-WAY-MATCH.md)
