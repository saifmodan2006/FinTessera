---
name: multi-company-review
description: Review explicitly granted companies through a managed workspace and preserve company boundaries in accounting evidence.
---

Use when a firm accountant requests read-only accounting evidence for an authorized client. Confirm the firm, company and accounting date. Use a managed browser session to open the company picker and select the explicitly granted company. Browser API workflows can use `GET /workspace/portfolio` and send `X-FinTessera-Company` with each company read.

Confirm the company in the workspace response before retrieving reports and exports. Retain the company ID with every downloaded result. Repeat scope selection for each authorized client. Stop if the company is absent or the grant has expired or been revoked. Keep the original accounting write roles and separate approval rules.

[Example](examples/example.md) · [Verification](tests/cases.md)
