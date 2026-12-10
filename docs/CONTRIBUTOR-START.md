# Contributor starting points

Use synthetic records. Keep published source and all examples free of customer names, tax identifiers, credentials and production exports. Start from the [contribution policy](https://github.com/saifmodan2006/FinTessera/blob/main/CONTRIBUTING.md).

Use the [preview feedback form](https://github.com/saifmodan2006/FinTessera/issues/new?template=preview-feedback.yml) for a reproducible accounting or setup finding. The [accountant review packet](ACCOUNTING-REVIEW-0.9.md) lists exact journal and forecast assertions to check with synthetic books.

| Area | First contribution | Check |
| --- | --- | --- |
| Agent Skills | Add a second evidence review case to the payable playbook | fintessera skills validate --root skills |
| MCP or connectors | Author a fixture for a rejected remote currency or an incorrect company in readback | python -m pytest tests/test_connectors.py tests/test_mcp.py |
| Financial validation | Add a synthetic cent-level rounding or duplicate-source case | python -m pytest tests/test_accounting.py tests/test_fx_settlement.py |
| Workflow templates | Add a read-only review definition with an independent checkpoint | python -m pytest tests/test_workflow_expansion.py |
| Benchmarks | Submit financially justified scenarios with independently defined expected outcomes | python scripts/bench_assistant.py |
| Native n8n | Check an accounting operation against synthetic workspace data | npm run build --prefix extensions/n8n |
| Design | Check evidence review at 390px and keyboard navigation | npm run test:e2e --prefix apps/web |
| Documentation | Reproduce a clean setup profile and document the environment and actual output | Follow the linked installation guide |

Keep an evaluation set frozen after it is used. Build development regressions from separate examples. For statutory contributions, include the governing source, jurisdiction, effective period, assumptions, and synthetic expected results. Open a proposal for qualified accounting review before treating any GST or TDS rule as authoritative.

## Start from a synthetic workspace

Use Python 3.12 to install the dependencies and editable package. Run the focused fixture before changing code.

```sh
python -m pip install -r requirements.lock -r requirements-test.in
python -m pip install --no-deps -e .
python -m pytest tests/test_accounting.py
```

Use Node.js 24 and Docker Compose for the browser workspace. The golden script provisions an isolated project and emits its financial assertions and restart evidence. [Installation profiles](INSTALL.md) · [Golden scenario](../scripts/golden.py)

## Add a skill or MCP capability

Copy the structure from [advance credit review](../skills/advance-credit-review/). Add a manifest with a unique name and description, a worked synthetic example, and a verification case. Map the procedure to an existing deterministic check or a typed, scoped tool. Inspect the package with `fintessera skills inspect NAME --root skills` before updating the discovery tests.

For a connector, start with the [reader contract](../apps/api/fintessera/connector_sdk.py). Normalize currency and identifiers before adding the tool in the [MCP gateway](../apps/api/fintessera/gateway.py). Test valid data, cross-company responses, expired credentials and a mismatching readback using fixtures. For write-capable preparation, run the scoped draft tests and keep posting approval in the workspace.

## Add a workflow or accounting scenario

Start from [the workflow templates](../apps/api/fintessera/workflows.py). Save a draft definition, export it, import it under a synthetic workspace, and check the independent review checkpoint. For a scheduled step, run the checkpoint across a restart and verify persisted results before and after the restart.

Write expected debits, credits, cash movements and source relationships before running an accounting fixture. Include a duplicate or stale request and compare the saved journals against the independently calculated result. Use the [migration test](../tests/test_migration_verify.py) or [credit test](../tests/test_credits.py) as a fixture pattern.

## Extend n8n and browser workflows

Define a typed operation in the [native n8n node](../extensions/n8n/nodes/FinTessera/FinTessera.node.ts) and use a fixed FinTessera route. Install the packed node and run the example with a synthetic workspace credential. Use existing n8n credential storage and keep financial approval out of the automation. [n8n setup](../extensions/n8n/README.md)

Add a focused interaction to the [workspace browser checks](../apps/web/tests/workspace.spec.ts). Test the action with keyboard focus, a narrow viewport, reduced motion where relevant, and the existing axe checks. Attach the rendered view and describe any unmet accessibility requirement in the pull request.
