---
name: fintessera-release-verification
description: Apply FinTessera repository checks when working on release verification.
---

# FinTessera release verification

Build the wheel and sdist with python -m build. Confirm packaging includes Alembic migrations. Build Docker images and run browser and golden tests before publishing.

Record the command outcome and unresolved gaps in docs/IMPLEMENTATION-STATUS.md.
