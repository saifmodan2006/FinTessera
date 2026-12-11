# Statutory evidence checks

The statutory registry selects a rule by jurisdiction, identifier, document date and optional pinned revision. Each revision records the government source and locator, its supported source snapshot dates, input and output schemas, calculation procedure, expected examples and professional review status. The evaluator returns a digest tying the source and version to the normalized input and result.

The first India check examines only the invoice serial's length and characters under CGST Rule 46(b). It can replay the CBIC compilations dated 30 December 2017 and 24 September 2021. Dates outside those snapshots return an unavailable result. Invoice series uniqueness, current-law validation, GST returns, input tax credits, TDS, HSN/SAC, MSME and payroll rules remain open. Independent professional review remains pending. [2017 CBIC compilation](https://cbic-gst.gov.in/pdf/cgst-rules-30122017.pdf) · [2021 CBIC compilation](https://cbic-gst.gov.in/pdf/24092021-CGST-Rules-2017-Part-A-Rules.pdf)

Query `GET /statutory/rules` with an authenticated company credential to see the exact input schema. Call `POST /statutory/evaluate` with the rule selection, `purpose`, and `evidence`. Use `synthetic_evaluation` in a synthetic workspace. Real-company evaluations require `accountant_review` and a company preparer or approver. The service only returns evidence for review and does not persist it or file any return.

Run `python -m pytest tests/test_statutory.py` to verify the published test cases, mismatch handling and private company permissions.

