# Security model

The shipping Compose profile is a synthetic local workspace. Its sample tokens are public. The private workspace initializer generates independent random credentials. The API stores their hashes and binds each identity to a tenant and role. The browser holds the credential and approval token in memory. The web proxy forwards credentials only to its configured origin with redirects disabled.

Financial requests use tenant-scoped queries and composite ledger keys. The controlled service serializes financial mutations per workspace. Approval binds to a journal digest and approver, expires after ten minutes, and is consumed only if the journal and verification commit together. Browser and MCP roles cannot directly modify posted lines. Reversals are new entries. Independent evidence readback detects a persisted difference.

Core import routes limit requests to 128 KiB. The dedicated document-review route accepts supported files up to 2 MiB. In Compose the parser has no network access and runs in a separate nonroot container. Imported text is treated as data. With explicit consent in a synthetic workspace, a configured planning provider receives the prompt and accounting check catalog. No document bytes, ledger results or workspace credentials are included. Provider output can select only authorized reads.

Tests cover credentials, role escalation, tenant isolation, malformed inputs, duplicate sources, approval expiry and replay, posting races, injected document instructions and readback mismatch. npm and pip advisory reports cover the selected dependency graphs at the time of testing.

The preview includes operator-enrolled members and expiring, revocable sessions. Production hosting still requires a deployment-specific review of authentication, TLS, external rate limits, encryption, retention, and backup recovery. No third-party penetration test or professional accounting audit was performed. See the [container and access controls](SECURITY-0.3.md).

The optional Streamable HTTP MCP process binds to loopback and accepts only managed read-scoped API credentials. Each request checks the host, any supplied origin, and the current credential. The tool database scope derives from that request's authenticated principal. [Transport scope](MCP-HTTP.md)
