# FinTessera 0.2 local preview

The original INR posting controls and synthetic acceptance path remain in use. The expansion adds migrations for intake, payments, banking and workflows without another database or worker service.

## Document review

The Documents view accepts PDF, PNG and JPEG up to 2 MiB. The local parser reads label/value pairs in PDFs with selectable text. It uses English Tesseract OCR for image uploads and for unreadable text on the first two PDF pages when Poppler is present. The parser supports eight PDF pages. It returns page and line evidence, identifies contradictory labels, and routes missing values to review. OCR categories describe the extraction method, not calibrated accuracy. PDF viewing and geometry overlays are outside this preview. The browser shows the source excerpts and editable journal inputs. Original upload bytes are not retained.

Extracted tax amounts and GSTIN patterns are observations. A preparer confirms only the reviewed invoice fields used to draft an INR journal and a separate human approves the posting. Tax eligibility, component mapping, rounding for statutory returns, and filing need qualified review.

## Invoice payments and banking

The Invoices view reads posted invoice balances and supports preparing a payment allocation in INR. Outstanding amounts are derived from posted invoice, payment, and reversal records. Payments must be applied in posting-date sequence per invoice, and posting checks the remaining amount under the same tenant lock used by the ledger. The invoice list is bounded to its most recent 200 records. This preview does not infer balances for earlier seed journals that lack invoice evidence.

The Bank reconciliation view imports CSV and UTF-8 XML OFX 2.x statements. OFX is limited to one INR bank account per workspace and links it to the existing cash account. An accountant selects and confirms either an exact cash entry or an exact two-entry group. Candidates are bounded by signed amount and within three dates on either side. The posting engine stays separate from bank matching. CSV imports use the same cash feed, so use the same bank account and avoid importing the same statement in both formats.

## Workflows and evidence

The workflow editor saves ordered node lists as versions. It supports the trial balance, bank review, invoice review, simulation and a separate human review checkpoint. Starting a workflow pins its version. Each manual advance stores a checkpoint and output in one database transaction. It rejects stale advances and supports cancellation. Three templates are bundled. The human checkpoint records operational review and conveys no financial write authorization.

Simulation shows account balances before and after the proposal as of its posting date. Ledger evidence traces approvals to journals and links invoice payments and bank matches. The exceptions view derives its bounded queue from bank items, document reviews and pending approvals.

## Integration and release scope

- The MCP server exposes 11 read-only stdio tools. The official SDK protocol test is the verification surface. AI client-specific setup imports remain untested.
- The ERPNext adapter needs an HTTPS instance with authorized, company-scoped read credentials. The TallyPrime reader consumes a locally exported XML ledger file. It requires a licensed local TallyPrime instance to verify an official export. Both connector tests use fixtures. TallyPrime company labels come from the operator.
- Local skill installation copies only the three reviewed documentation files for a selected skill. It executes no imported code. A remote marketplace, dependency solver and permission scanning remain open.
- The GitHub composite action checks a posted journal with a reader credential. Its underlying script can be tested locally. Hosted Actions and Marketplace publication require an authorized repository.
- External document, commerce, payment, banking and tax service integrations need authorized endpoints and test accounts. Model-driven agents, multi-currency ledgers, tax engines, scheduled or branching automation and client-managed teams are outside the tested release scope.
