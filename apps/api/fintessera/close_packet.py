"""Collect dated, read-only evidence for independent period review."""

from calendar import monthrange
from datetime import date, timedelta
from hashlib import sha256
from typing import Annotated, Literal

from pydantic import Field, model_validator
from sqlalchemy import and_, select

from . import cash_flow, credits, fixed_assets, inventory, ledger, procurement, statements, subledger
from .bank_feed import GroupedMatch
from .bank_reconciliation import BankClaim
from .intake import DocumentReview
from .models import BankRow, Journal, Line, Period, Run, Workspace
from .schemas import Input, PostingDate, Proposal, Reference
from .statements import Statement

DETAIL_LIMIT = 100


class ExpectedInvoice(Input):
    direction: subledger.InvoiceDirection
    party: Reference
    number: Reference
    booked: PostingDate

    def key(self):
        return self.direction, self.party.casefold(), self.number.casefold(), self.booked.isoformat()


class Adjustment(Input):
    reference: Reference
    explanation: Annotated[str, Field(min_length=1, max_length=300)]
    proposal: Proposal


class CloseEvidence(Input):
    expected_invoices: Annotated[list[ExpectedInvoice], Field(max_length=100)] = Field(default_factory=list)
    statements: Annotated[list[Statement], Field(max_length=12)] = Field(default_factory=list)
    purchases: Annotated[list[procurement.PurchaseMatch], Field(max_length=12)] = Field(default_factory=list)
    adjustments: Annotated[list[Adjustment], Field(max_length=12)] = Field(default_factory=list)

    @model_validator(mode="after")
    def unique_sources(self):
        for name, keys in (
            ("invoice", [row.key()[:3] for row in self.expected_invoices]),
            ("statement", [(row.direction, row.party.casefold()) for row in self.statements]),
            ("purchase", [(row.supplier.casefold(), row.order.casefold()) for row in self.purchases]),
            ("adjustment", [row.reference.casefold() for row in self.adjustments]),
        ):
            if len(keys) != len(set(keys)):
                raise ValueError(f"Duplicate {name} evidence")
        return self


class ClosePacket(Input):
    kind: Literal["month_end_packet"]
    period_start: PostingDate
    period_end: PostingDate
    reporting_range: bool = Field(default=False, exclude_if=lambda value: not value)
    evidence: CloseEvidence | None = Field(default=None, exclude_if=lambda value: value is None)

    @model_validator(mode="after")
    def complete_month(self):
        last = monthrange(self.period_start.year, self.period_start.month)[1]
        if self.period_start == date.min or not 0 <= (self.period_end - self.period_start).days <= 365:
            raise ValueError("Select a valid date range of up to 366 days")
        if not self.reporting_range and (self.period_start.day != 1 or self.period_end != self.period_start.replace(day=last)):
            raise ValueError("Select the first and last days of one calendar month")
        if self.evidence is not None:
            dates = [row.booked for row in self.evidence.expected_invoices]
            dates.extend(row.proposal.booked for row in self.evidence.adjustments)
            if any(not self.period_start <= day <= self.period_end for day in dates):
                raise ValueError("Expected invoices and proposed adjustments must belong to the selected period")
            if any(row.as_of != self.period_end for row in self.evidence.statements):
                raise ValueError("Statement cutoffs must match the close date")
        return self


def journal_evidence(db, tenant, cutoff):
    query = (select(Journal.id, Journal.booked, Journal.memo, Journal.currency, Journal.source,
                    Journal.reversal_of, Run.digest, Run.source, Run.reversal_of,
                    Line.position, Line.account, Line.debit, Line.credit)
             .join(Run, and_(Run.tenant == Journal.tenant, Run.id == Journal.run_id))
             .outerjoin(Line, and_(Line.tenant == Journal.tenant, Line.journal_id == Journal.id))
             .where(Journal.tenant == tenant, Journal.booked <= cutoff)
             .order_by(Journal.booked, Journal.id, Line.position))
    fingerprint = sha256()
    groups = 0
    unverified = []
    current_id = None
    lines = []
    failed = 0

    def check_entry():
        nonlocal failed
        if current_id is not None and (not source_matches or not lines or ledger.digest({
            "booked": booked.isoformat(), "memo": memo, "currency": currency, "lines": lines,
        }) != expected):
            failed += 1
            if len(unverified) < DETAIL_LIMIT:
                unverified.append(current_id)

    for row in db.execute(query.execution_options(yield_per=200)):
        identifier, day, title, unit, source, reversal, digest, expected_source, expected_reversal, _, account, debit, credit = row
        fingerprint.update(bytes.fromhex(ledger.digest([identifier, day.isoformat(), *row[2:]])))
        if identifier != current_id:
            check_entry()
            groups += 1
            current_id, booked, memo, currency, expected = identifier, day, title, unit, digest
            source_matches = source == expected_source and reversal == expected_reversal
            lines = []
        if account is not None:
            lines.append({"account": account, "debit": debit, "credit": credit})
    check_entry()
    return {"sha256": fingerprint.hexdigest(), "journal_count": groups,
            "unverified": unverified, "unverified_count": failed}


def bank_evidence(db, tenant, start, cutoff):
    query = (select(BankRow.reference, BankRow.booked, BankRow.amount, BankRow.provenance,
                    BankRow.matched_journal, GroupedMatch.journal_id, BankClaim.batch_id)
             .outerjoin(GroupedMatch, and_(GroupedMatch.tenant == BankRow.tenant,
                                         GroupedMatch.reference == BankRow.reference))
             .outerjoin(BankClaim, and_(BankClaim.tenant == BankRow.tenant, BankClaim.reference == BankRow.reference))
             .where(BankRow.tenant == tenant, BankRow.booked.between(start, cutoff))
             .order_by(BankRow.booked, BankRow.reference, GroupedMatch.journal_id))
    fingerprint = sha256()
    unmatched = []
    unmatched_count = 0
    count = 0
    current_reference = None
    for reference, booked, amount, provenance, matched, grouped, batch in db.execute(query.execution_options(yield_per=200)):
        day = booked.isoformat()
        fingerprint.update(bytes.fromhex(ledger.digest([reference, day, amount, provenance, matched, grouped, batch])))
        if reference != current_reference:
            count += 1
            current_reference = reference
            if not (matched or grouped or batch):
                unmatched_count += 1
                if len(unmatched) < DETAIL_LIMIT:
                    unmatched.append({"reference": reference, "booked": day, "amount_minor": amount})
    return {"sha256": fingerprint.hexdigest(), "rows": count, "unmatched_count": unmatched_count,
            "unmatched": unmatched}


def document_evidence(db, tenant, cutoff):
    query = (select(DocumentReview.id, DocumentReview.sha256, DocumentReview.extraction, Run.status)
             .outerjoin(Run, and_(Run.tenant == DocumentReview.tenant, Run.id == DocumentReview.prepared_run))
             .where(DocumentReview.tenant == tenant).order_by(DocumentReview.id))
    fingerprint = sha256()
    pending = []
    pending_count = 0
    for identifier, source, extraction, status in db.execute(query.execution_options(yield_per=200)):
        booked = extraction.get("fields", {}).get("booked", {}).get("value")
        try:
            booked = date.fromisoformat(booked) if booked else None
        except (TypeError, ValueError):
            booked = None
        if booked and booked > cutoff:
            continue
        fingerprint.update(bytes.fromhex(ledger.digest([identifier, source, extraction, status])))
        if status != "verified":
            pending_count += 1
            if len(pending) < DETAIL_LIMIT:
                pending.append({"document_id": identifier, "sha256": source, "status": status or "unprepared"})
    return {"sha256": fingerprint.hexdigest(), "pending_count": pending_count, "pending": pending}


def collect(db, tenant, node, *, require_open=True):
    start, cutoff = node.period_start, node.period_end
    period = db.scalar(select(Period).where(Period.tenant == tenant, Period.start <= start, Period.end >= cutoff))
    eligible = bool(period and not period.locked)
    if require_open and not eligible:
        raise ledger.LedgerError("Select a month within an open accounting period", 409)
    workspace = db.get(Workspace, tenant)
    closing = ledger.report(db, tenant, cutoff)
    opening = ledger.report(db, tenant, start - timedelta(days=1))
    aging = {side: subledger.aging(db, tenant, side, cutoff).model_dump(mode="json")
             for side in ("purchase", "sale")}
    register = [item.model_dump(mode="json") for item in credits.balances(db, tenant, cutoff) if item.remaining_minor]
    foreign = []
    foreign_count = 0
    for run, jid, booked, applied in db.execute(subledger.invoice_rows(tenant, cutoff).where(
            Run.evidence["fx"]["rate"]["currency"].as_string().is_not(None)).execution_options(yield_per=200)):
        invoice = subledger.invoice_summary(run, jid, booked, int(applied))
        if invoice["remaining"] > 0:
            foreign_count += 1
            if len(foreign) < DETAIL_LIMIT:
                foreign.append({"invoice_id": invoice["id"], "number": invoice["number"],
                                "remaining_inr_minor": invoice["remaining"]})
    journals = journal_evidence(db, tenant, cutoff)
    bank = bank_evidence(db, tenant, start, cutoff)
    documents = document_evidence(db, tenant, cutoff)
    counts = {"unmatched_bank_rows": bank["unmatched_count"], "pending_documents": documents["pending_count"],
              "unapplied_credits": len(register), "open_foreign_invoices": foreign_count,
              "unverified_journals": journals["unverified_count"],
              "unbalanced_trial_balance": int(closing["debits"] != closing["credits"])}
    result = {
        "format": "fintessera.close-preparation/v1", "company": workspace.name, "company_id": workspace.id,
        "currency": workspace.currency, "period_start": start.isoformat(), "period_end": cutoff.isoformat(),
        "period_eligible": eligible, "trial_balance": closing, "aging": aging,
        "period_profit_and_loss": {key: closing[key] - opening[key] for key in ("revenue", "expense", "profit")},
        "balance_sheet": {key: closing[key] for key in ("asset", "liability", "equity", "profit")},
        "journals": journals, "bank": bank, "documents": documents, "exceptions": counts,
        "unapplied_credit": register[:DETAIL_LIMIT], "open_foreign_invoices": foreign, "detail_limit": DETAIL_LIMIT,
        "manual_review": ["Source completeness", "Supplier and customer statements",
                          "Three-way purchase matching", "Adjustments and tax treatment"],
    }
    if node.evidence is not None:
        checks, counts, pending = supporting_checks(db, tenant, node, eligible)
        result.update(format="fintessera.close-preparation/v2", supporting_checks=checks,
                      exceptions={**result["exceptions"], **counts}, manual_review=pending)
    assets = fixed_assets.report(db, tenant, cutoff)
    stock = inventory.report(db, tenant, cutoff)
    if assets["assets"]:
        due = []
        for asset in assets["assets"]:
            policy = fixed_assets.AssetInput.model_validate({name: asset[name] for name in fixed_assets.AssetInput.model_fields})
            if asset["status"] == "active":
                unpaid = fixed_assets.allowed_depreciation(policy, cutoff) - asset["accumulated_minor"]
                if unpaid > 0:
                    due.append({"asset_id": asset["id"], "unposted_minor": unpaid})
        assets["unposted_depreciation"] = due
        result["fixed_assets"] = assets
        result["exceptions"]["asset_review"] = len(due) + sum(bool(row["difference_minor"]) for row in assets["controls"])
    if stock["products"]:
        result["inventory"] = stock
        result["exceptions"]["inventory_differences"] = sum(bool(row["difference_minor"]) for row in stock["products"])
    if db.scalar(select(cash_flow.Policy.version).where(cash_flow.Policy.tenant == tenant).limit(1)) is not None:
        cash = cash_flow.statement(db, tenant, start, cutoff)
        result["cash_flow"] = cash
        result["exceptions"]["cash_classification"] = len(cash["exceptions"])
    checked = {"Fixed assets": "fixed_assets", "Inventory": "inventory"}
    result["manual_review"] = [label for label in result["manual_review"] if checked.get(label) not in result]
    snapshot = ledger.digest([result, ledger.digest(register)])
    return result | {"snapshot_sha256": snapshot}


def supporting_checks(db, tenant, node, eligible):
    evidence = node.evidence
    start, cutoff = node.period_start, node.period_end
    wanted = {row.key(): row for row in evidence.expected_invoices}
    posted = {}
    if wanted:
        query = subledger.invoice_rows(tenant, cutoff)
        for run, journal_id, booked, _ in db.execute(query.execution_options(yield_per=200)):
            fields = run.evidence["fields"]
            key = (fields["direction"], fields["party"].casefold(), fields["number"].casefold(), booked.isoformat())
            if key in wanted:
                posted[key] = journal_id
    completeness = [
        row.model_dump(mode="json") | {"status": "posted" if key in posted else "missing", "journal_id": posted.get(key)}
        for key, row in wanted.items()
    ]
    comparison = [statements.reconcile(db, tenant, row).model_dump(mode="json") for row in evidence.statements]
    purchases = [procurement.compare(row) for row in evidence.purchases]
    adjustments = []
    for row in evidence.adjustments:
        preview = None
        problem = "Accounting period is unavailable"
        if eligible:
            try:
                preview = ledger.simulate(db, tenant, row.proposal)
                problem = None
            except ledger.LedgerError as error:
                problem = str(error)
        adjustments.append(row.model_dump(mode="json") | {"simulation": preview, "problem": problem})
    duplicates, duplicate_count = possible_duplicate_documents(db, tenant, start, cutoff)
    checks = {"evidence_sha256": ledger.digest(evidence.model_dump(mode="json")),
              "expected_invoices": completeness, "statements": comparison, "purchases": purchases,
              "adjustments": adjustments, "possible_duplicate_documents": duplicates}
    counts = {"missing_expected_invoices": sum(row["status"] == "missing" for row in completeness),
              "statement_discrepancies": sum(row["needs_review"] for row in comparison),
              "purchase_discrepancies": sum(row["status"] != "matched" for row in purchases),
              "possible_duplicate_document_groups": duplicate_count,
              "adjustments_for_review": len(adjustments)}
    manual = ["Source completeness beyond supplied manifest", "Fixed assets", "Inventory", "Tax treatment"]
    for side, category in (("purchase", "Supplier statements"), ("sale", "Customer statements")):
        if not any(row.direction == side for row in evidence.statements):
            manual.append(category)
    if not evidence.purchases:
        manual.append("Three-way purchase matching")
    return checks, counts, manual


def possible_duplicate_documents(db, tenant, start, cutoff):
    query = (select(DocumentReview.id, DocumentReview.sha256, DocumentReview.extraction)
             .where(DocumentReview.tenant == tenant).order_by(DocumentReview.id))
    groups = {}
    for identifier, fingerprint, extract in db.execute(query.execution_options(yield_per=200)):
        fields = extract.get("fields", {})
        number, booked, total = (fields.get(name, {}).get("value") for name in ("number", "booked", "total"))
        if not all(isinstance(value, str) and value for value in (number, booked, total)):
            continue
        if not start.isoformat() <= booked <= cutoff.isoformat():
            continue
        groups.setdefault((number.casefold(), booked, total), []).append({"id": identifier, "sha256": fingerprint})
    duplicates = [{"number": number, "booked": booked, "total": total, "document_count": len(sources),
                   "sources": sources[:DETAIL_LIMIT]}
                  for (number, booked, total), sources in sorted(groups.items()) if len(sources) > 1]
    return duplicates[:DETAIL_LIMIT], len(duplicates)
