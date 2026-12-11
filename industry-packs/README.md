# Install the workflow packs

These source packages install through the FinTessera workflow import endpoint and run against existing accounting records. Choose a synthetic company to try the included July 2026 examples. Verify that the period is open and provision distinct preparer and approver identities.

1. Load each pack's `manifest.json` and its `close.workflow.json`. As a company preparer, send the workflow bundle to `POST /workflows/{slug}/import` with `expected_version: 0`. A changed bundle needs a new checksum and the current expected version.
2. In **Workflows**, start the imported version and prepare the package. Review the trial balance, supporting checks and unresolved items. The firm example supplies an expected supplier invoice, and the retail example reads current company inventory when configured.
3. Install the pack's `skill` directory in your agent client. Use a company-bound read credential and the listed MCP tools. A separate approver reviews the saved package in FinTessera.

The retail fixture receives 10 units for ₹1,400 after 10 opening units valued at ₹1,000. A five-unit issue costs ₹600 and leaves 15 units valued at ₹1,800. The fixture also posts a ₹900 sale and a separate ₹400 supplier bill. The firm fixture deliberately omits one requested invoice. Run `python -m pytest tests/test_industry_packs.py` for the packaged workflow and approval checks.

The packs prepare close evidence. Daily shop data feeds, client reminder delivery and production policy review remain open.

