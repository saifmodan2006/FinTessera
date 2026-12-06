# FinTessera stdio MCP developer preview

Install the wheel and its pinned dependencies in an isolated Python 3.12 environment. Run fintessera mcp over stdio. The client must supply the absolute database URL or path and a tenant-scoped credential through environment configuration. The example JSON uses only public synthetic demo values.

The default catalog is read-only. To opt in to preparation, have the database operator issue a dedicated accountant credential with fintessera member draft-api WORKSPACE USER, and set FINTESSERA_MCP_ALLOW_DRAFTS=1 in the server environment. This adds one tool that simulates the journal and saves a pending draft. A separate authorized approver uses the workspace to review and post it. There is no MCP posting path.

The automated test verifies stdio initialization and tool invocation with the official Python SDK. Client-specific plugin installation and MCP Registry publication remain to be verified.

The 0.4 gateway adds list_accounting_checks, run_accounting_check and get_report_evidence, bringing the default catalog to 16 tools. Check execution uses deterministic accounting reads under the credential's tenant. Report evidence links a bounded contribution list to existing posted-journal traces.
