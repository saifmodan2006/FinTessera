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
