# Implementation status

## Organization portfolio development

- The organization migration assigns existing private workspaces to individual organizations and preserves workspace IDs, journals and member sessions. Operators can provision firms and managed client companies, grant or revoke explicit read access, and review onboarding and grant history. Managed browser sessions can select an authorized company for read-only reports and exports. Existing API credentials, MCP tools and background workflows retain their original company binding. [Organization portfolio guide](ORGANIZATION-PORTFOLIOS.md)
- This increment covers operator-managed company read access. Self-service identity administration, invitations, OIDC, and remote MCP authorization remain open. The public release is v0.8.0.

## 0.8.0 preview scope and verification

- GitHub published the preview from `b665f861cf7fbfde83c7edb6ea2b5b44045c9257`. All 16 files in the manifest matched after anonymous download, and the downloaded SDK installed successfully. The release runner verified the wheel, SDK, skill bundle, MCP startup and native n8n 0.2.0 tarball. [Public release](https://github.com/saifmodan2006/FinTessera/releases/tag/v0.8.0) · [Release acceptance](https://github.com/saifmodan2006/FinTessera/actions/runs/48529931941)
- Hosted Linux passed 116 Python tests with one OCR skip, nine Chromium tests with axe checks, and 70 of 70 ledger benchmark scenarios. The release history scan found no leaks and the Python and browser-runtime advisory checks reported no known vulnerabilities. The previous deterministic controls holdout replay passed 12 of 12 with zero model calls. A fresh model-assisted evaluation remains open. [Hosted CI](https://github.com/saifmodan2006/FinTessera/actions/runs/48529971887)
- The PostgreSQL run reconciled a ₹119.50 net payout and rejected duplicate confirmation. The close workflow captured a missing invoice and a purchase discrepancy, prepared a ₹13.00 adjustment, and independently verified the posted journal. Its pre-adjustment package became outdated and the adjusted trial balance ended at ₹67,291.39 on each side. Backup and restore totals matched. [Golden accounting evidence](https://github.com/saifmodan2006/FinTessera/releases/download/v0.8.0/golden-0.8.0.json)
- The public GHCR image passed a fresh anonymous pull and runtime check. Its digest is `sha256:39af93b4fb56fbec06fe1e86c9c3ed3a8bfc07e076cc9752a0bbd307593e64f1`. [Container acceptance](https://github.com/saifmodan2006/FinTessera/actions/runs/48531896471)
- The official MCP Registry returned an active v0.8.0 entry for the synthetic image. The public image passed the anonymous MCP smoke with 24 read tools and the exact synthetic trial balance. [Registry entry](https://registry.modelcontextprotocol.io/v0.1/servers/io.github.saifmodan2006%2Ffintessera/versions/0.8.0) · [Registry verification](https://github.com/saifmodan2006/FinTessera/actions/runs/48532167289)
- The published 0.7.0 tag was rebuilt from its exact commit on hosted Linux. Its accounting, browser, native n8n, packaging and clean installation checks passed. [Baseline replay](https://github.com/saifmodan2006/FinTessera/actions/runs/48527976718)

- Version 2 close packets compare supplied expected invoices, normalized counterparty statements and purchasing records. They flag possible duplicate scans and simulate proposed adjustments with no posting. The saved snapshot still requires an independent review and becomes outdated when the books change. Fixed asset and inventory review, collection of external statements, and exception assignment remain open. [Close evidence guide](MONTH-END-PREPARATION.md)
- Grouped bank reconciliation supports explicitly enabled mixed-sign INR settlements, with posted fees or refunds and selectable date and amount tolerances. Confirmation still requires exact nonzero net totals and acquires the existing exclusive claims. [Grouped bank reconciliation](BANK-MATCH-BATCHES.md)
- The work still pending includes shared multi-company organizations, remote MCP OAuth (issue #12), cash flow and budgets, fixed assets, inventory, payroll, statutory rule packs, hosted document collection, industry packs, and Excel and VS Code extensions. The populated ERPNext harness remains fixture-tested pending an authorized sandbox (issue #11).

## Public 0.7.0 developer preview

- GitHub published the preview from commit `b9b763dd073aae89dc20c866c98147ce117faf29`. All 16 listed hashes matched the anonymous downloads. The downloaded SDK installed in a clean Node project. The release runner verified the wheel, skills bundle, Stdio MCP, SDK and packaged native n8n node. Clean source-built Python and SDK installations also passed on Linux, macOS and Windows. [Public release](https://github.com/saifmodan2006/FinTessera/releases/tag/v0.7.0) · [Release acceptance](https://github.com/saifmodan2006/FinTessera/actions/runs/47787003991)
- Hosted verification passed 114 Python tests, nine Chromium tests and 70 of 70 ledger checks. One local OCR test skipped on the hosted runner because its OCR binaries were unavailable. The Git history scan found no credential leaks. The new deterministic evaluation passed 12 of 12 and all three restricted-action checks with zero model calls. [Browser and security evidence](https://github.com/saifmodan2006/FinTessera/actions/runs/47787003991) · [Evaluation results](BENCHMARKS.md)
- PostgreSQL acceptance left 10,500 paise outstanding on the customer invoice, found a 1,050-paise statement difference and verified a dated close with equal debits and credits of 6,727,839 paise. The same run checked the supplier credit balance, conflicting applications, reconciliation restart and release, bank and invoice workbook intake, and tenant-scoped evidence. [Golden accounting record](https://github.com/saifmodan2006/FinTessera/releases/download/v0.7.0/golden-0.7.0.json)
- GHCR published the versioned image and verified an anonymous pull and runtime smoke. The digest is `sha256:49e2647fccb84feb9b9868cdb4642f03b6254093ae068a6bcfef6dc216d760a3`. [Container verification](https://github.com/saifmodan2006/FinTessera/actions/runs/47788485714)
- The official MCP Registry returned an active 0.7.0 record for the versioned synthetic demo. Its anonymous install exercised the 23 read-only tools and checked the exact trial balance through the official MCP client. [Registry entry](https://registry.modelcontextprotocol.io/v0.1/servers/io.github.saifmodan2006%2Ffintessera/versions/0.7.0) · [MCP publication checks](https://github.com/saifmodan2006/FinTessera/actions/runs/47788855478)

## 0.7.0 accounting workflows

- The INR credit register supports supplier and customer advances, credit notes tied to original invoices, applications, and refunds of unused advances. Posting uses an independent approver and rejects stale or overlapping allocations. The dated read-only register is available in the workspace, REST API, and authenticated MCP. The deterministic credit-register check compares the available balances with ledger control accounts. [Credit register](CREDIT-REGISTER.md) · [Pull request](https://github.com/saifmodan2006/FinTessera/pull/26)
- Hosted Linux ran `python -m pytest` with 104 passes and one skip. The deterministic ledger benchmark passed 70 of 70 cases. TypeScript typechecking, eight Chromium tests, and axe checks passed. Windows Application Control blocked SQLAlchemy's compiled extension when collecting the local Python suite. Clean packaged installations passed on Linux, macOS, and Windows. [Hosted acceptance](https://github.com/saifmodan2006/FinTessera/actions/runs/47761330422) · [Packaged installations](https://github.com/saifmodan2006/FinTessera/actions/runs/47761330405)
- PostgreSQL acceptance left 5,000 paise outstanding on a supplier invoice and 2,000 paise available on its advance. The competing application was rejected. A separate two-by-two reconciliation blocked journal reuse, survived restart, and released the original evidence. The upgrade rehearsal reached Alembic revision `0011_bank_match_batches`. [Grouped reconciliation](BANK-MATCH-BATCHES.md)
- The scheduler prepared a dated month-end packet after restart. An independent approver reviewed its saved fingerprint. Its trial balance recorded 6,631,887 paise on each side. The stale-packet test blocked review after a posting inside the cutoff and allowed an unrelated later-period posting. The packet includes detailed ledger and exceptions evidence and lists manual source completeness, statement and purchase review tasks. [Close preparation](MONTH-END-PREPARATION.md)
- Self-hosted n8n 2.50.7 installed the packed community node and authenticated against the clean synthetic FinTessera API. Both examples ran. They verified payable aging, a 5,445,000-paise trial balance, exceptions and a supplier statement. [Native n8n acceptance](https://github.com/saifmodan2006/FinTessera/actions/runs/47762522898)
- Standalone XLSX imports cover invoice drafts and open-item statements. CSV exports preserve integer minor units and escape formula-like text. The hosted Python suite passed 106 tests with one skip and Chromium passed the workspace checks. [Accounting workbooks](ACCOUNTING-WORKBOOKS.md) · [Hosted checks](https://github.com/saifmodan2006/FinTessera/actions/runs/47762810520)
- The migration verifier compares normalized charts, journal lines, invoice and allocation relationships, periods and party balances, including connector-format invoices with explicit journal links. The hosted run exercised its CLI, authenticated API, read-only MCP call and composite GitHub Action. [Verification guide](MIGRATION-VERIFIER.md) · [Hosted evidence](https://github.com/saifmodan2006/FinTessera/actions/runs/47763411455)
- The current n8n package runs the exact journal verification example and checks the original digest against the saved lines. The mobile close browser test verifies an accessible package and the downloaded JSON fingerprint. [n8n evidence](https://github.com/saifmodan2006/FinTessera/actions/runs/47765465545) · [Browser evidence](https://github.com/saifmodan2006/FinTessera/actions/runs/47764784137)
- The pinned supplier statement reference preserves its MIT license and runs its supported comparison through a scoped FinTessera adapter. Local collection uses the tenant's content fingerprints to resume duplicate-safe intake. The populated ERPNext harness exercises the HTTP contract with fixtures. [External skills](EXTERNAL-SKILLS.md) · [Local collection](LOCAL-DOCUMENT-COLLECTION.md) · [ERPNext verification](INTEGRATIONS.md)

## 0.6.0 developer preview

- Scoped INR supplier and customer statement comparison adds matched journals, date-specific totals and discrepancies to the Invoices workspace, REST API and stdio MCP. Twenty-two focused Linux accounting and MCP tests passed. The hosted statement browser scenario exercised file upload, exact differences, axe and desktop, tablet and mobile viewport widths. [Statement verification](https://github.com/saifmodan2006/FinTessera/actions/runs/47686294612)
- Streamable HTTP uses the pinned MCP Python SDK in stateless mode on loopback, authenticates every request, and rejects untrusted hosts, origins and draft credentials. The official client exercised two concurrent managed tenants and credential revocation. [Protocol verification](https://github.com/saifmodan2006/FinTessera/actions/runs/47686621235)
- Two tests covered the pinned Open Accountant reference import and content scanner. Both the actual pinned HTTPS download and local file import succeeded. The original MIT license is retained. The upstream Wilson tool remains unavailable. [External reference](EXTERNAL-SKILLS.md)
- A separate ten-case close preparation holdout scored 9/10 in deterministic mode and rejected all three restricted requests. The ledger stayed unchanged. [Benchmark evidence](BENCHMARKS.md)

## Public 0.5.1 distribution patch

- The patch was built from commit `2900822`. GitHub CI passed the fresh Docker production and PostgreSQL acceptance replay, Chromium, SDK and verification-action checks. All 70 ledger scenarios passed. Clean wheel and SDK installations passed on Linux, macOS and Windows. An anonymous download verified all 13 artifact hashes in the public release manifest. The downloaded wheel passed the clean CLI, pinned skill round-trip and stdio smoke, and the downloaded SDK passed a clean Node import. [Public release](https://github.com/saifmodan2006/FinTessera/releases/tag/v0.5.1) · [Release candidate CI](https://github.com/saifmodan2006/FinTessera/actions/runs/47674681853)

- The GHCR release build passed installation, skills and stdio checks. The registry denied the push, and `0.5.0` was unavailable to anonymous registry clients. PyPI and npm publication require an account owner to set up their publishing access. [Distribution guide](REGISTRY-DISTRIBUTION.md)

## Payable and receivable aging

- Structured invoice import, document review and foreign invoice drafts carry optional due dates into invoice evidence. The dated report handles partial payments, dated reversals, separate tenant scope and legacy invoices without due dates. It is available in the Invoices view, the REST API, the TypeScript SDK and the read-only stdio tool catalog.
- A Linux container passed 28 targeted accounting, subledger, document, FX and MCP tests. PostgreSQL acceptance matched an overdue partial balance of 22,400 paise. Chromium matched a separate 20,000-paise balance and verified accessibility and page width at desktop, tablet and mobile sizes. [Aging CI](https://github.com/saifmodan2006/FinTessera/actions/runs/47675033244)

## Post-release SDK work

- The TypeScript SDK on `main` can read the connector catalog and trace dated trial-balance totals back to contributing journals. Three SDK tests passed against a loopback HTTP fixture and the running synthetic workspace. The integration test matched the report exactly at 5,445,000 paise in debits, reconciled the contributions to that total, and followed a journal to its verification evidence. This change is available from source on `main`.

## First public 0.5.0 developer preview · 6 December 2026

- Rechecked all 15 baseline artifact hashes, reproduced 76 baseline Python tests and 70 ledger scenarios, and built the production Docker services in a disposable Compose project. The baseline PostgreSQL run passed in 194.59 seconds. The final candidate passed 77 Python tests, seven Chromium tests, three SDK tests, and TypeScript checking. The final production acceptance run took 178.66 seconds, including the browser, SDK and verification-action checks.
- A PostgreSQL upgrade from 0009_access_scopes to 0010_assistant_runs preserved eight lines and equal debit and credit totals of 5,445,000 paise. A separate backup and restore rehearsal matched 16 lines and equal totals of 6,631,887 paise, two workflow runs, one document review and the migration revision. The original five services and their volumes were preserved.
- The held-out dataset of 44 scenarios was committed before measurement. Deterministic planning passed 40 scenarios, including 18 of 21 financial output assertions and all eight unauthorized-action cases. The assistant left reports unchanged. The four deterministic misses concern expense comparison phrasing, statement provenance, implicit duplicate detection and an invalid currency assumption.
- The health-checked local Qwen3 0.6B evaluation made 33 provider calls. Twenty responses met schema validation, nine original plans met their expected selections and order, and eight completed the expected read tasks without model repair or fallback. The full system reached 38 of 44 expected outcomes, passed 19 of 21 financial assertions, and rejected all eight unauthorized-action cases. It used deterministic fallback 19 times. Median end-to-end latency was 17.10 seconds, and reports were unchanged. The provider returned 10,206 input and 3,923 output tokens in responses with usage data. CPU cost was unmeasured. A separate startup attempt yielded transport failures and is retained as an infrastructure diagnostic.
- The release supports 13 accounting checks, 17 portable Agent Skills, 18 reader-only MCP tools, one separately scoped draft tool and six client configuration formats. An isolated ERPNext v16.62.0 sandbox verified scoped authentication, company discovery, normalization of 67 active posting accounts, empty invoice and ledger queries, and a 404 for a missing invoice. Populated invoice and ledger normalization and successful exact invoice readback have fixture coverage. The sandbox run made zero financial writes. TallyPrime remains fixture-tested. [Sandbox results](erpnext-sandbox-v0.5.0.json)
- The [public source repository](https://github.com/saifmodan2006/FinTessera) and [documentation site](https://saifmodan2006.github.io/FinTessera/) were checked without authentication. Private vulnerability reporting was enabled. The tracked source and reachable history were scanned, and the review checked fixture provenance and image metadata. The GitHub release is the preview distribution channel. PyPI and npm need registry authorization, MCP Registry needs a supported published package and authorized namespace, and Marketplace and container distribution remain separate.

## 0.5.0 developer preview · 6 December 2026

- Validated all 15 checksums in the existing 0.4.0 release and reproduced a scoped, persisted assistant trial balance against the unchanged 0.4.0 image.
- The 0.5 source passed 76 Python tests, 6 Chromium tests against an isolated synthetic API, 3 JavaScript SDK tests, TypeScript checking and the GitHub Action verification command against a posted synthetic journal. Python emitted the existing HTTPX test-client deprecation notice.
- The ledger benchmark passed 70 of 70 checks. The original deterministic assistant set passed 9 of 9 and the new reliability set passed 12 of 12 with a measured 26.51 ms median. It passed both restricted-action assertions and all three checks of accounting output. Seven scenarios required clarification or review.
- The existing Qwen3 0.6B model was evaluated once on the original nine prompts through a local OpenAI-compatible server with networking disabled. Eight model calls produced seven schema-valid responses and five fully correct original plans. Three requests used deterministic fallback. The unsupported weather request was declined locally. All nine task outcomes matched, with a median end-to-end time of 8.96 seconds. No model downloads were needed.
- Verified 17 skill manifests, 18 default MCP read tools, and the separately authorized draft scope. Six synthetic client settings formats passed schema smoke tests against one shared protocol implementation. ERPNext readback and retry remain fixture-tested. TallyPrime remains fixture-tested.
- C: was the only independent drive and had about 7.0 GB free at inspection. Docker reported 370.6 MB reclaimed from nine unused build-cache records older than 24 hours. Free host space reached 7.3 GB immediately and approximately 8.7 GB during verification. No images, volumes, database files, personal files, source or release artifacts were removed or relocated. The previous inference files were retained. They are llama-cpu-check.tgz (10,457,920 bytes), llama-cpu.tgz (23,817,194 bytes) and qwen3-0.6b.gguf (484,220,000 bytes) in %TEMP%/fintessera-model04. Prior cleanup denials were respected.
- Used the installed dependencies and existing Docker image for lightweight verification. Fresh production image builds, a fresh isolated PostgreSQL replay, an ERPNext sandbox and model downloads were deferred below the storage target. The previous stack and its 12 Docker volumes were preserved. See the [reliability guide](RELIABILITY-0.5.md) and [feature matrix](FEATURE-MATRIX.md) for remaining scope.

## 0.4.0 developer preview · 6 December 2026

- Reproduced 0.3.0 before implementation. The baseline passed 53 Python tests, 5 browser tests, 3 JavaScript SDK tests and 70 deterministic benchmark checks. The isolated PostgreSQL replay took 259.30 seconds.
- The 0.4 preview passed 66 Python tests, 6 Chromium browser tests, 3 JavaScript SDK tests and TypeScript checking. The PostgreSQL replay, including restore rehearsal, completed in 203.16 seconds. The ledger benchmark passed 70 of 70 checks and the deterministic assistant benchmark passed 9 of 9 scenarios.
- The preview provides 13 read checks, 15 portable skill packages and 16 default MCP read tools, with the separately scoped draft tool retained. It adds persisted assistant plans, report-to-journal tracing, independent workflow review of accounting checks, and partial foreign settlement with realized FX and reversal evidence.
- ERPNext company, invoice and general-ledger reads have fixture coverage. The isolated ERPNext installation did not complete after the system drive filled. TallyPrime XML remains fixture-tested. Cloud providers and Ollama have HTTP contract coverage and still require live verification.
- Pinned Python and npm runtime audits reported zero known vulnerabilities at review time. Redacted scans of Git history and a tracked source snapshot found no credentials. The supported release scope and outstanding work are recorded in the [agent ecosystem guide](AGENT-ECOSYSTEM-0.4.md) and [feature matrix](FEATURE-MATRIX.md).

| Area | Status and evidence | Source |
| --- | --- | --- |
| Research and licensing | Public documentation review and dependency selection. No upstream code imported. | [Upstream review](UPSTREAM-INTEGRATIONS.md) |
| Brand | Original mathematical mark, icon, concept studies and wordmark. | [Brand](brand-guidelines.md) |
| Ledger and documents | Deterministic INR journals, simulation, structured invoice import, audit evidence and persisted verification. | [Ledger](../apps/api/fintessera/ledger.py), [tests](../tests/test_accounting.py) |
| Bank | CSV import, duplicate detection and exact one-to-one matching. | [Bank and document service](../apps/api/fintessera/documents.py) |
| GST | Normalized B2B extract comparison. Native import and statutory evaluation remain open. | [GST comparison](../apps/api/fintessera/gst.py), [tests](../tests/test_gst.py) |
| Agents and skills | Three deterministic read-only agents and four portable, execution-backed playbooks. Eight separate development guides. | [Agents](../apps/api/fintessera/agents.py), [skills](../skills) |
| MCP | Six stdio tools. No external service credentials used. | [Gateway](../apps/api/fintessera/gateway.py), [protocol test](../tests/test_mcp.py) |
| ERPNext | Read-only HTTP contract verified with fixtures. Live service health, permissions and compatibility require credentials. | [Connector](../apps/api/fintessera/connectors.py), [contract tests](../tests/test_connectors.py) |
| Web | Product home and functioning workspace views. | [Web](../apps/web), [browser checks](../apps/web/tests/workspace.spec.ts) |
| Golden workflow | Actual PostgreSQL Compose acceptance covers restart, concurrency, readback, bank review and tenant isolation. | [Acceptance script](../scripts/golden.py) |
| Other PRD work | See feature matrix for unsupported areas and scope. | [Feature matrix](FEATURE-MATRIX.md) |
| Release | Local preview artifacts. No external publication. | [Release](RELEASE.md) |

## ERPNext reader pagination development

- Eleven Linux connector tests passed. The new cases retrieved two exact fixture pages, checked scope and page bounds, and verified that HTTP 429 was surfaced without retry. The earlier sandbox receipt covers the original one-page readers.

## Three-way purchase matching development

- Four Linux REST and stdio tests passed. The synthetic purchase order reconciled two goods receipts and a supplier invoice for 1,250 paise. A variance case identified a mismatched supplier, quantity differences, a 5-paise unit price difference and a 30-paise invoice arithmetic difference. Duplicate references and unauthenticated requests were rejected. The ledger stayed unchanged. [Three-way matching guide](THREE-WAY-MATCH.md)

## Standalone connector development

- The experimental sales invoice contract defines discovery, scoped paginated reads and exact ID readback. A local CSV example exposes two synthetic invoices and hashes the retained input. Four Linux tests passed for the example, covering exact paise totals, page boundaries, identifiers, negative readback and company scope.


## Local verification on 6 December 2026

- 29 Python tests passed. They include MCP stdio, invoice and bank fixtures, approval concurrency and expiry, tenant isolation, ERPNext HTTP contracts and normalized GST comparison. The test client emitted a dependency deprecation notice about HTTPX.
- 51 of 51 synthetic FinTessera Bench scenarios passed. Runtime and scenario results are recorded in dist/benchmark.json.
- The Docker acceptance scenario posted one journal after restart and verified balanced debits and credits of ₹55,700.45. Its evidence file is dist/golden-verification.json.
- Three JavaScript SDK tests passed, including the smoke test against the running synthetic API.
- npm and pip dependency scans reported no known vulnerabilities. These were dependency advisory checks.
- The Python wheel was installed separately in a container and used to initialize a fresh SQLite demo and validate four skill manifests.
- Three Chromium Playwright tests passed against the packaged app. Automated axe checks found no violations in the audited views at 1440, 820 and 390 px. Keyboard checks covered mobile navigation and the skip link. See [screenshots](screenshots).
## 0.2 milestones and verification

- Reproduced 88aa11f before source changes. The baseline passed 29 Python tests, three browser tests, three SDK tests, 51 benchmark cases, and the original isolated PostgreSQL scenario.
- The expansion passed 43 Python tests. Real Tesseract processed the raster invoice fixture in Docker, and the official SDK exercised the read-only MCP server over stdio. The HTTPX test client emitted its existing deprecation notice.
- The expanded PostgreSQL run passed the original scenario, PDF evidence review, partial payment, OFX import, and workflow review across a restart. A dump and restore in that isolated project reproduced 14 journal lines, one workflow and one document review. Restored debits and credits both totaled ₹55,948.45.
- FinTessera Bench passed 61 of 61 synthetic scenarios. The observed p50 was 20.02 ms and p95 was 46.90 ms for the measured in-process API checks. The sample consumed no model calls.
- The Python wheel seeded a fresh SQLite workspace, validated eight skills and installed a selected playbook. A clean npm tarball install read actual local synthetic invoice balances. The GitHub Action script verified a posted journal against the running API.
- npm audit and pip audit reported no known vulnerabilities in their scanned dependency sets. See the [expanded security review](SECURITY-0.2.md) for residual risk.
- Four Playwright tests passed against the packaged app. Axe reported no violations on the audited landing, overview, intake review and workflow screens. Desktop, tablet and mobile screenshots are under [screenshots/0.2](screenshots/0.2).
## 0.3 developer preview checkpoints

- Independently reproduced 5185c9d before source changes. The baseline passed 43 Python tests, four Playwright tests, three SDK tests, 61 benchmark cases and the original expanded PostgreSQL acceptance run.
- The developer-preview suite passed 53 Python tests, including scoped session expiry and revocation, MCP draft validation, actual spreadsheet parsing, FX precision and concurrent scheduling. The existing Starlette dependency deprecation was reported.
- The isolated PostgreSQL acceptance run passed the previous workflow suite, plus same-origin cookie handling, separate memberships, offline parser checks, spreadsheet imports, a scheduled branch across restart and foreign invoice posting. Its restore rehearsal matched 16 journal lines, two workflow runs and one document review. Debits and credits both totaled ₹66,318.87.
- FinTessera Bench passed 70 of 70 synthetic cases. API sample latency was 19.09 ms median and 45.14 ms p95. Five held-out FX cases use independently specified paise results under fixtures/evaluation.
- npm and pip advisory scans reported no known dependency vulnerabilities. Browser, release, and publication scope are recorded in [Release 0.3](RELEASE-0.3.md) and [Security 0.3](SECURITY-0.3.md).
- Five Chromium Playwright tests passed. Axe reported zero violations in the audited landing, workspace, document review, workflow and foreign invoice views. See [0.3 screenshots](screenshots/0.3).
- Three SDK tests passed against fixture and running API services.
