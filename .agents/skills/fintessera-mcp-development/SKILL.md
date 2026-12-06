---
name: fintessera-mcp-development
description: Apply FinTessera repository checks when working on mcp development.
---

# FinTessera mcp development

Run python -m pytest tests/test_mcp.py. Require explicit schemas and document which operations are exposed. Keep approval and execution outside the stdio gateway.

Record the command outcome and unresolved gaps in docs/IMPLEMENTATION-STATUS.md.
