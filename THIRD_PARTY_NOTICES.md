# Third-party notices

The project installs these direct dependencies independently. Package metadata and bundled license files govern redistribution. Transitive runtime versions are listed in requirements.lock and apps/web/package-lock.json.

| Dependency | License |
| --- | --- |
| FastAPI, Pydantic, SQLAlchemy, Alembic, official MCP Python SDK | MIT |
| Uvicorn | BSD-3-Clause |
| pypdf | BSD-3-Clause |
| Psycopg 3 | LGPL-3.0-only |
| HTTPX | BSD-3-Clause |
| Next.js, React, axe Playwright integration | MIT |
| Lucide | ISC with source-specific upstream notices |
| Playwright, TypeScript | Apache-2.0 |
| PostgreSQL | PostgreSQL License |

Docker images inherit operating-system and runtime licenses from their pinned base images. Existing development guides under .agents/skills retain their upstream terms. The project-specific guides are the directories named fintessera-*.

The document container also installs Tesseract (Apache-2.0), the English Tesseract training data, Poppler utilities (GPL-licensed), and Liberation fonts (SIL Open Font License). These components run as separate processes or data packages and retain their distributor-provided licenses.

The spreadsheet reader uses openpyxl and et_xmlfile (MIT), and defusedxml (Python Software Foundation License). See the package metadata and distributions for the applicable licenses.

The optional reviewed Invoice Aging reference belongs to Open Accountant and carries its upstream MIT license. FinTessera downloads or reads the pinned files at the operator's request and preserves the original license alongside the reference. [Attribution and revision](docs/EXTERNAL-SKILLS.md)
