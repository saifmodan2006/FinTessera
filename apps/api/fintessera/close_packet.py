"""Collect dated, read-only evidence for independent period review."""

from calendar import monthrange
from datetime import date, timedelta
from hashlib import sha256
from typing import Literal

from pydantic import model_validator
from sqlalchemy import and_, select

from . import credits, ledger, subledger
from .bank_feed import GroupedMatch
from .bank_reconciliation import BankClaim
from .intake import DocumentReview
from .models import BankRow, Journal, Line, Period, Run, Workspace
from .schemas import Input, PostingDate

DETAIL_LIMIT = 100


class ClosePacket(Input):
    kind: Literal["month_end_packet"]
    period_start: PostingDate
    period_end: PostingDate

    @model_validator(mode="after")
    def complete_month(self):
        last = monthrange(self.period_start.year, self.period_start.month)[1]
        if (self.period_start == date.min or self.period_start.day != 1
                or self.period_end != self.period_start.replace(day=last)):
            raise ValueError("Select the first and last days of one calendar month")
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
    snapshot = ledger.digest([result, ledger.digest(register)])
    return result | {"snapshot_sha256": snapshot}
