# Repository conventions

- Use integer minor units with explicit currency precision. Reject imbalance, duplicate sources and writes to closed periods.
- Scope every record to the authenticated tenant. Apply corrections with reviewed reversals.
- Require distinct preparation and approval identities and verify persisted records after posting.
- Keep MCP read-only by default. Explicitly scoped credentials may prepare drafts without approval or posting. Keep secrets and real financial data out of tests and logs.
- Run python -m pytest and npm run typecheck --prefix apps/web. Update docs/IMPLEMENTATION-STATUS.md with evidence.
