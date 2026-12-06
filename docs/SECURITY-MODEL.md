# Security model

The shipping Compose profile is a synthetic local workspace. Its sample tokens are public. The private workspace initializer generates independent random credentials. The API stores their hashes and binds each identity to a tenant and role. The browser holds the credential and approval token in memory. The web proxy forwards credentials only to its configured origin with redirects disabled.

Financial requests use tenant-scoped queries and composite ledger keys. The controlled service serializes financial mutations per workspace. Approval binds to a journal digest and approver, expires after ten minutes, and is consumed only if the journal and verification commit together. Browser and MCP roles cannot directly modify posted lines. Reversals are new entries. Independent evidence readback detects a persisted difference.

Files have a 128 KiB upload limit. Invoice extraction uses explicit fields. Supported PDFs carry JSON metadata and are never rendered in the browser. The limited PDF parser policy is intended for trusted synthetic inputs. Imported text is displayed as data. The preview has no autonomous model execution or arbitrary MCP client runtime.

Tests cover credentials, role escalation, tenant isolation, malformed inputs, duplicate sources, approval expiry and replay, posting races, injected document instructions and readback mismatch. npm and pip advisory reports cover the selected dependency graphs at the time of testing.

Before hosting sensitive books, add managed authentication and revocation, TLS termination, network controls and rate limiting, confidential file parsing isolation, encryption and key management, retention and deletion controls, and an operational backup and restore process. No third-party penetration test or professional accounting audit was performed.
