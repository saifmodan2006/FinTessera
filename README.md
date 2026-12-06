# FinTessera

![FinTessera wordmark](branding/wordmark.svg)

**Intelligent Automation. Trusted Accounting.**

FinTessera is a local-first accounting automation preview. Turn a structured invoice into a balanced journal, simulate the effect on the books, approve the reviewed entry, then compare the posted lines with the original proposal and source evidence. The demo runs with synthetic INR books and no paid AI account.

![FinTessera running in a desktop browser](docs/screenshots/0.3/workspace-1440.png)

## Five-minute start

Requires Docker with Compose.

```sh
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

- Exact INR double-entry posting, fiscal-period enforcement, reversals, trial balance, balance sheet totals and profit and loss.
- Structured invoice imports with source hashes. Bank CSV review with exact cash matches, duplicates and uncategorized transactions.
- Normalized purchase-to-GSTR-2B comparison with duplicate and discrepancy review.
- Persistent review states, separate approver identity, token expiry, single-use posting and readback evidence.
- Conversational plans over 13 accounting checks, 17 portable accounting skills and 18 reader-only stdio MCP tools.
- Original-currency payments and partial invoice settlement with dated INR cash and realized exchange gains and losses.
- ERPNext company, sales invoice and general-ledger reads with HTTP contract coverage.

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

Contributions follow [CONTRIBUTING.md](CONTRIBUTING.md). Original source is licensed under [MIT](LICENSE). Third-party dependencies retain their terms.
## 0.2 expansion

The workspace now includes a PDF and local OCR review queue, posted invoice balances and partial payments, OFX imports, two-journal bank matching, and a versioned workflow editor. See the [expansion guide](docs/EXPANSION-0.2.md) and [security review](docs/SECURITY-0.2.md).

Run the original and expanded scenarios together against isolated PostgreSQL services with python scripts/golden.py --expanded. The expansion checks document review, payment allocation, evidence, bank import and persisted workflow review after restart.
## 0.3 developer preview

Managed workspace members can sign in using an operator-enrolled account. The standalone parser container runs offline. The workspace now supports recurring read-side workflows, forward branching, limited spreadsheet imports and foreign invoice quotation with an exact dated rate.

Read the [developer documentation](http://127.0.0.1:3017/docs), [release notes](docs/RELEASE-0.3.md), [security controls](docs/SECURITY-0.3.md), [connector guide](docs/CONNECTOR-DEVELOPMENT.md), and [roadmap](docs/ROADMAP.md). Run python scripts/golden.py --expanded --preview for the PostgreSQL developer-preview checks.

## 0.4 developer preview

Open **Agents** to propose accounting checks, review the selected tools, and run the plan. Use the deterministic planner without credentials or configure one of the supported inference providers for an explicitly synthetic workspace. The [agent ecosystem guide](docs/AGENT-ECOSYSTEM-0.4.md) covers provider setup, evaluation and FX settlements.

## 0.5 developer preview

Use the [reliability and client setup guide](docs/RELIABILITY-0.5.md) for the lightweight installation, planner evaluation, skill pinning and MCP settings.

[Installation profiles](docs/INSTALL.md) · [Public documentation](https://saifmodan2006.github.io/FinTessera/) · [Contributor starting points](docs/CONTRIBUTOR-START.md)
