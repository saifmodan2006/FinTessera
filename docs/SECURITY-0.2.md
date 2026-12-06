# FinTessera 0.2 security review

The release remains a local preview. The demo Compose file contains public synthetic credentials and publishes only on loopback.

- Untrusted documents are processed in bounded subprocesses. The API sends only file bytes, media type and a reduced environment. Linux applies memory, file output and CPU limits to the worker. Parsing and OCR have timeouts and extraction capacity is capped. Files created for OCR are temporary. This is process-level resource containment and does not establish an operating-system security sandbox for hostile files.
- Legacy invoice PDF metadata uses the same worker path. Extraction never confers permission to post. The operations inbox and evidence graph only return data associated with the supplied workspace credential.
- Imported OFX data is checked for a single bank account and currency. DTD and entity declarations are unsupported. A grouped match reserves each journal, and one tenant transaction serializes competing confirmations.
- A workflow run pins a version and advances only the expected checkpoint. It cannot invoke arbitrary network calls or payment operations. Its human review requirement is independent of ledger posting approval.
- The CLI and JavaScript SDK use HTTPS or loopback HTTP. The TallyPrime file reader needs no network credentials.

The targeted tests cover wrong-media and oversized uploads, missing or conflicting invoice values, cross-tenant reviews, competing payments, reused journal matches, stale workflow checkpoints, and prior approval and replay controls. Production authorization, session and token lifecycle, tenant-isolated database roles, general rate limits, dedicated parser sandboxing, retention, encryption and third-party security review remain open.
