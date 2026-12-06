# Implementation status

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


## Local verification on 6 December 2026

- 29 Python tests passed. They include MCP stdio, invoice and bank fixtures, approval concurrency and expiry, tenant isolation, ERPNext HTTP contracts and normalized GST comparison. The test client emitted a dependency deprecation notice about HTTPX.
- 51 of 51 synthetic FinTessera Bench scenarios passed. Runtime and scenario results are recorded in dist/benchmark.json.
- The Docker acceptance scenario posted one journal after restart and verified balanced debits and credits of ₹55,700.45. Its evidence file is dist/golden-verification.json.
- Three JavaScript SDK tests passed, including the smoke test against the running synthetic API.
- npm and pip dependency scans reported no known vulnerabilities. These were dependency advisory checks.
- The Python wheel was installed separately in a container and used to initialize a fresh SQLite demo and validate four skill manifests.
- Three Chromium Playwright tests passed against the packaged app. Automated axe checks found no violations in the audited views at 1440, 820 and 390 px. Keyboard checks covered mobile navigation and the skip link. See [screenshots](screenshots).
