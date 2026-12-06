---
name: invoice-document-review
description: Extract and correct source-backed invoice fields using verified FinTessera workspace operations.
---

# Extract and correct source-backed invoice fields

Requires a tenant-scoped workspace and an authenticated preparer. Approval operations require a separate approver. Use the corresponding FinTessera workspace view or its documented API operations.

Upload PDF, PNG or JPEG from Documents. Compare source excerpts against the original, select purchase or sale, and correct missing, conflicting or OCR fields. Confirm draft preparation. Validate that source hash, corrections and page evidence are present. Send the draft to a separate approver.

Keep original financial data in its workspace. If permissions or evidence are missing, stop and request accountant review. See [example](examples/example.md) and [tests](tests/cases.md).
