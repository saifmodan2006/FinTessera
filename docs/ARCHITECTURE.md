# Architecture

The monorepo groups the deployable web UI under apps/web and the service under apps/api. The Python package contains the ledger, HTTP API, extension interfaces, stdio gateway and CLI so they share the same accounting rules. SQLAlchemy maps a normalized ledger schema. Alembic applies its initial version to SQLite or PostgreSQL. A local single-document workflow uses the relational database instead of a separate worker or message broker.

```mermaid
flowchart LR
  User[Accountant] --> Web[Next.js workspace]
  Web --> API[FastAPI]
  CLI[CLI] --> API
  MCP[Stdio MCP] --> Core[Accounting services]
  API --> Core
  Core --> DB[(PostgreSQL or SQLite)]
  CLI --> Connector[ERPNext read adapter]
```

```mermaid
stateDiagram-v2
  [*] --> Pending
  Pending --> Approved: separate approver confirms digest
  Pending --> Cancelled: preparer cancels
  Approved --> Approved: reapprove after expiry
  Approved --> Verified: post and compare within a transaction
```

```mermaid
sequenceDiagram
  participant P as Preparer
  participant A as Approver
  participant S as Ledger service
  participant D as Database
  P->>S: Upload invoice
  S->>D: Store source digest and draft
  P->>S: Simulate exact proposal
  S-->>P: Financial changes
  A->>S: Approve reviewed digest
  S->>D: Store token hash and expiry
  A->>S: Execute single-use token
  S->>D: Insert journal and read back lines
  S->>D: Commit journal, workflow state and audit event
  A->>S: Export verification
  S-->>A: Independently read persisted result
```

```mermaid
erDiagram
  WORKSPACE ||--o{ IDENTITY : owns
  WORKSPACE ||--o{ ACCOUNT : owns
  WORKSPACE ||--o{ PERIOD : owns
  WORKSPACE ||--o{ RUN : scopes
  RUN ||--o| JOURNAL : posts
  JOURNAL ||--|{ LINE : contains
  ACCOUNT ||--o{ LINE : classifies
  WORKSPACE ||--o{ BANK_ROW : imports
  WORKSPACE ||--o{ AUDIT_EVENT : records
```

## Architectural decisions

1. INR amounts use integer paise and currency metadata. The supported proposal and invoice formats reject excess precision. Reports aggregate journal lines.
2. Each mutation locks the workspace revision and commits related records together. Posting includes readback within the transaction and exposes a separate post-commit verification endpoint.
3. Tenant identity comes from the bearer credential. Composite foreign keys within the ledger preserve tenant scope.
4. MCP exposes typed read tools. The remote ERPNext reader is operator configured and runs from the CLI with a separate credential.

The 0.2 migrations separate original document evidence, invoice payment allocations, bank feed identity, grouped matches, and workflow version/checkpoint persistence. Financial journals remain the source of booked balances. Workflow checkpoints record read-side operations and review without extending financial write privileges. The intake worker isolates local PDF/OCR processing from the API process.
