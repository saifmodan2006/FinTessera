# Upstream integration review

Initial documentation review on 6 December 2026. No upstream source was incorporated. Projects marked deferred still require a pinned source and security review before adoption.

| Project | Published licensing to verify at adoption | Decision |
| --- | --- | --- |
| [OPEN Finance Skills](https://github.com/bankopen/finance-skills), [OpenAccountant Skills](https://github.com/openaccountant/skills) | Review individual skill terms | Reference only |
| [ComplyEaze Bridge](https://github.com/ComplyEaze/bridge) | Apache-2.0 | Candidate. Verify TallyPrime version, company identity and readback |
| [ERPNext](https://github.com/frappe/erpnext) | GPL-3.0 | External API candidate |
| [Odoo](https://github.com/odoo/odoo) | LGPL-3.0 Community, separate Enterprise terms | External API candidate |
| [PaddleOCR](https://github.com/PaddlePaddle/PaddleOCR) | Apache-2.0, check model terms | Deferred OCR candidate |
| [LangGraph](https://github.com/langchain-ai/langgraph) | MIT | Deferred |
| [Temporal](https://github.com/temporalio/temporal) | MIT server | Deferred |
| [Activepieces](https://github.com/activepieces/activepieces) | Community and commercial components | Deferred |
| [MCP Python SDK](https://github.com/modelcontextprotocol/python-sdk) | MIT | Pinned 1.30.0 for stdio |
| [MCP TypeScript SDK](https://github.com/modelcontextprotocol/typescript-sdk) | MIT | Deferred |
| [Agent Skills](https://agentskills.io/specification) | Published specification | Original portable instructions |
| [Intuit](https://developer.intuit.com/) and [Xero](https://developer.xero.com/) | Vendor terms | Candidates for sandbox evaluation |

ERPNext was selected for a read-only fixture contract using the official Frappe API. Live verification still requires an authorized company and credentials. [Frappe REST API](https://docs.frappe.io/framework/user/en/api/rest)
## Expansion integration decisions

- Use the pinned pypdf dependency for text and metadata. Run it in a bounded child process. Use Tesseract and Poppler for local OCR and rendering. Docker pins Tesseract 5.5.0-1+b1 and Poppler 25.03.0-5+deb13u4. No upstream OCR source is copied. [pypdf extraction documentation](https://github.com/py-pdf/pypdf/blob/main/docs/user/extract-text.md) · [Tesseract](https://tesseract-ocr.github.io/tessdoc/Command-Line-Usage.html)
- Add an offline TallyPrime ledger export reader. TallyPrime packaging and live authentication remain with the operator. Keep ERPNext on its existing Frappe REST adapter. [TallyPrime export guide](https://help.tallysolutions.com/export-data-in-tally/) · [Frappe REST API](https://docs.frappe.io/framework/user/en/api/rest)
- Use the documented signed amounts and account-bound record IDs for OFX 2.x banking XML. [FDX OFX specification](https://financialdataexchange.org/wp-content/uploads/2025/12/OFX-Banking-Specification-v2.3.pdf)
- Persist short ordered workflows in the existing database. Temporal remains a candidate for scheduled or distributed orchestration. [Temporal source](https://github.com/temporalio/temporal)
