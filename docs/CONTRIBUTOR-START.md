# Contributor starting points

Use synthetic records. Keep published source and all examples free of customer names, tax identifiers, credentials and production exports. Start from the [contribution policy](https://github.com/saifmodan2006/FinTessera/blob/main/CONTRIBUTING.md).

| Area | First contribution | Check |
| --- | --- | --- |
| Agent Skills | Add a second evidence review case to the payable playbook | fintessera skills validate --root skills |
| MCP or connectors | Author a fixture for a rejected remote currency or an incorrect company in readback | python -m pytest tests/test_connectors.py tests/test_mcp.py |
| Financial validation | Add a synthetic cent-level rounding or duplicate-source case | python -m pytest tests/test_accounting.py tests/test_fx_settlement.py |
| Workflow templates | Add a read-only review definition with an independent checkpoint | python -m pytest tests/test_workflow_expansion.py |
| Benchmarks | Submit financially justified scenarios with independently defined expected outcomes | python scripts/bench_assistant.py |
| Design | Check evidence review at 390px and keyboard navigation | npm run test:e2e --prefix apps/web |
| Documentation | Reproduce a clean setup profile and document the environment and actual output | Follow the linked installation guide |

Keep an evaluation set frozen after it is used. Build development regressions from separate examples. For statutory contributions, include the governing source, jurisdiction, effective period, assumptions, and synthetic expected results. Open a proposal for qualified accounting review before treating any GST or TDS rule as authoritative.
