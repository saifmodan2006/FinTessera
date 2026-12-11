# FinTessera

[![FinTessera checks](https://github.com/saifmodan2006/FinTessera/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/saifmodan2006/FinTessera/actions/workflows/ci.yml)

![FinTessera wordmark](branding/wordmark.svg)

**Intelligent Automation. Trusted Accounting.**

FinTessera is a local-first accounting automation preview. Turn a structured invoice into a balanced journal, simulate the effect on the books, approve the reviewed entry, then compare the posted lines with the original proposal and source evidence. The demo runs with synthetic INR books and no paid AI account.

[Developer preview downloads](https://github.com/saifmodan2006/FinTessera/releases) · [Installation profiles](docs/INSTALL.md) · [Public documentation](https://saifmodan2006.github.io/FinTessera/)

![FinTessera running in a desktop browser](docs/screenshots/0.3/workspace-1440.png)

## Five-minute start

Requires Docker with Compose.

```sh
git clone --branch v0.11.1 --depth 1 https://github.com/saifmodan2006/FinTessera.git
cd FinTessera
docker compose up -d --build --wait
```

1. Open the [demo workspace](http://127.0.0.1:3017/workspace?demo=1).
2. In **Documents**, choose **Use sample invoice** or upload [the JSON fixture](fixtures/purchase-invoice.json). Select **Simulate posting** to review the draft.
3. Sign out and enter the synthetic approver credential `second-pair-of-eyes`.
4. In **Approvals**, open the pending draft. Simulate, approve the reviewed entry and post.
5. In **General ledger**, open the posted journal and download its verification report.

The demo preparer credential is `paper-and-ink`. The read-only credential is `ledger-reader`. These credentials are for synthetic records. The Compose ports are bound to loopback.

Open [API documentation](http://127.0.0.1:8088/docs) for endpoints and request schemas. Stop containers with `docker compose down` to retain the database volume.

## What works

- [Stripe payout and Shopify order review](docs/ECOMMERCE-SETTLEMENTS.md), [firm portfolio tasks](docs/FIRM-PORTFOLIO-TASKS.md) and [installable firm and retail close workflows](industry-packs/README.md).
- [Google Drive selected-file collection](docs/DRIVE-COLLECTION.md) and [dated statutory evidence checks](docs/STATUTORY-RULES.md). The Drive integration has synthetic contract coverage. Statutory rules remain under professional review.

- Exact INR double-entry posting, fiscal-period enforcement, reversals, trial balance, balance sheet totals and profit and loss.
- Structured invoice imports with source hashes, PDF extraction review and local OCR. Bank CSV, OFX and spreadsheet review with exact cash matches, duplicates and uncategorized transactions.
- Normalized purchase-to-GSTR-2B comparison with duplicate and discrepancy review.
- Persistent review states, separate approver identity, token expiry, single-use posting and readback evidence.
- Conversational plans over 14 deterministic accounting checks, 25 portable skills, and 32 read-only MCP tools. Stdio and authenticated loopback HTTP remain available. Deployments can opt into OAuth-protected HTTPS. [MCP setup](docs/MCP-PREVIEW.md) · [Remote setup](docs/MCP-OAUTH.md)
- Dated payable and receivable aging, supplier and customer statement reconciliation, and normalized three-way purchase matching. [Statement comparison](docs/STATEMENT-RECONCILIATION.md) · [Purchase matching](docs/THREE-WAY-MATCH.md)
- Original-currency payments and partial invoice settlement with dated INR cash and realized exchange gains and losses.
- Versioned workflows with scheduled reads, human review checkpoints and digest-checked export and import.
- Managed companies with explicit portfolio reads, delegated read-grant administration, expiring invitations and optional company-bound OIDC sign-in. [Organization setup](docs/ORGANIZATION-PORTFOLIOS.md) · [OIDC setup](docs/OIDC-SESSIONS.md)
- ERPNext company and posting account reads verified in a synthetic sandbox. Populated invoice and ledger reads and the TallyPrime XML adapter have fixture coverage. [Connector verification](docs/INTEGRATIONS.md)

For a standalone installation, download the Python wheel, npm tarball, MCP bundle or Agent Skills archive from the release. [Downloads and checksums](https://github.com/saifmodan2006/FinTessera/releases) · [Installation profiles](docs/INSTALL.md)

## Accounting workflows

- Reconcile the fixed asset register, depreciation and disposals to posted journals. [Fixed assets](docs/FIXED-ASSETS.md)
- Track warehouse quantities and moving-average COGS, partial returns and booked stock valuation. [Inventory](docs/INVENTORY.md)
- Assign and independently resolve accounting cases. Compare original-currency and converted INR amounts before confirming foreign bank groups. [Accounting cases](docs/ACCOUNTING-CASES.md) · [Foreign bank reconciliation](docs/FOREIGN-BANK.md)

- Prepare INR advances, invoice-linked credit notes, applications and unused advance refunds for independent posting approval. Review dated balances and control accounts. [Credit register](docs/CREDIT-REGISTER.md)
- Compare groups of up to three bank rows and three posted cash journals. Approvers can confirm exact totals and release matches with an audit reason. [Grouped reconciliation](docs/BANK-MATCH-BATCHES.md)
- Schedule month-end preparation and export a dated package with financial statements, source evidence and unresolved items. Review checks the saved fingerprint against the current books. [Month-end preparation](docs/MONTH-END-PREPARATION.md)
- Reconcile direct-method cash flow, compare monthly and annual account budgets, and model upcoming customer receipts and supplier payments. [Cash flow](docs/CASH-FLOW.md) · [Financial planning](docs/FINANCIAL-PLANNING.md)
- Import invoice and statement workbooks, download spreadsheet-safe exports, or use the native community node from a self-hosted n8n instance. [Accounting workbooks](docs/ACCOUNTING-WORKBOOKS.md) · [Native n8n installation](extensions/n8n/README.md)
- Verify a normalized migration, collect authorized local documents, and compare a posting's recorded state with its evidence. [Migration verifier](docs/MIGRATION-VERIFIER.md) · [Local collection](docs/LOCAL-DOCUMENT-COLLECTION.md) · [Posting recovery](docs/POSTING-RECOVERY.md)

## Development

Use Python 3.12 and Node.js 24. Install Python dependencies in a virtual environment.

```sh
python -m pip install -r requirements.lock -r requirements-test.in
python -m pip install --no-deps -e .
fintessera demo
fintessera serve
```

Run the web process from another terminal. Set `FINTESSERA_DEMO=1` on the server only when you want startup to seed the synthetic demo automatically.

```sh
npm ci --prefix apps/web
npm run dev --prefix apps/web -- --port 3017
```

Use `fintessera --help` for the CLI. Run `fintessera init "My books" --start 2026-04-01 --end 2027-03-31` to create a new workspace and save the three generated credentials privately. Keep preview deployments local. The [security model](docs/SECURITY-MODEL.md) describes the controls and production gaps.

## Verification and contribution

```sh
python -m pytest
python scripts/bench.py
python scripts/golden.py
npm run test:e2e --prefix apps/web
```

The golden scenario creates and removes its own synthetic Compose project. Run Playwright with the default Compose project up. See [architecture](docs/ARCHITECTURE.md), [integrations and MCP](docs/INTEGRATIONS.md), [bench methodology](docs/BENCHMARKS.md), [implementation status](docs/IMPLEMENTATION-STATUS.md), [feature matrix and roadmap](docs/FEATURE-MATRIX.md), and [release artifacts](docs/RELEASE.md).

Contributions follow [CONTRIBUTING.md](CONTRIBUTING.md). Original source is licensed under [MIT](LICENSE). Third-party dependencies retain their terms. [Changelog](CHANGELOG.md) · [Roadmap](docs/ROADMAP.md) · [Contributor starting points](docs/CONTRIBUTOR-START.md)
