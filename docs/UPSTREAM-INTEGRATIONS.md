# Upstream integration review

## Industry expansion source checks

The repository and license checks below record the upstream snapshots inspected for the industry preview. Existing compatibility tests cover the pinned OPEN reference and FinTessera's own fixture adapters. Executable integrations require separate runtime and authorization evidence.

| Upstream snapshot | License checked | Integration status |
| --- | --- | --- |
| [OpenAccountant Skills](https://github.com/openaccountant/skills/tree/f5abe381f24b5b7d59f1d0b4a825b14494ff2034) | MIT | Reference catalog. No upstream code executes. |
| [OPEN Finance Skills](https://github.com/bankopen/finance-skills/tree/8cbec39ce6c121c8d91cd637e8e09f2ba812e5f4) | MIT | The existing digest-pinned supplier statement reference maps to FinTessera's tenant-scoped comparison. |
| [ComplyEaze Bridge](https://github.com/ComplyEaze/bridge/tree/f0febb9c0af3425f19572ad4670b9cf3b86302b6) | Apache-2.0 | Candidate for separately authorized TallyPrime read verification. |
| [ERPNext](https://github.com/frappe/erpnext/tree/15e34ae0c8e0ed108a5d825ac7736de409cb9ad8) | GPL-3.0 | The official API adapter remains fixture-verified. A populated sandbox is pending. |
| [Odoo Community](https://github.com/odoo/odoo/tree/82139e809131a3e0407c61e5bfa1623cf2208e4c) | LGPL-3.0 | External API candidate. |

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
## Developer preview decisions

| Upstream | Adopted capability or comparison | Release boundary |
| --- | --- | --- |
| [Openpyxl](https://pypi.org/project/openpyxl/) and [defusedxml](https://pypi.org/project/defusedxml/) | Pinned workbook parser and hardened XML dependency | Supported bank statement layout only; parser loads no formulas or external workbook links |
| [Temporal scheduling](https://github.com/temporalio/temporal/blob/main/docs/architecture/schedules.md) | Compared catch-up and overlap behavior | Local PostgreSQL scheduler coalesces missed intervals; no distributed workflow runtime |
| [Official MCP SDK](https://github.com/modelcontextprotocol/python-sdk) | Structured protocol implementation and stdio integration tests | Optional draft scope only; external publication and supported client tests remain open |
| [ComplyEaze Bridge](https://github.com/ComplyEaze/bridge) | Compared local Tally workflow and authorization boundaries | FinTessera reads offline XML file fixtures; no bridge source or voucher writer was adopted |
| [Frappe REST authentication](https://docs.frappe.io/framework-git/rest-api/authentication) | Existing ERPNext authorization contract | Verified via fixture transport; authorized sandbox remains open |
| [Gitleaks](https://github.com/gitleaks/gitleaks) | Pinned offline history scan before packaging | A clean scan checks known secret patterns and is not a provenance or data review |
