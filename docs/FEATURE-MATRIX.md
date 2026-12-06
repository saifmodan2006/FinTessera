# Feature matrix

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
