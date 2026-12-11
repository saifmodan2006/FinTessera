"""Bounded exact reconciliation with explicit, reversible approver claims."""

from bisect import bisect_left, bisect_right
from collections import defaultdict
from datetime import date
from heapq import nsmallest
from itertools import combinations
from typing import Annotated
from uuid import UUID, uuid4

from pydantic import Field
from sqlalchemy import ForeignKey, ForeignKeyConstraint, JSON, String, and_, func, select
from sqlalchemy.orm import Mapped, mapped_column

from . import bank_feed, ledger
from .models import BankRow, Base, Line
from .schemas import Input, Reference
from .subledger import active_journals

GROUP_LIMIT = 3
ROW_LIMIT = 20
DATE_WINDOW = 3
MAX_DATE_WINDOW = 14
MAX_TOLERANCE = 50_000
RESULT_LIMIT = 20


class MatchBatch(Base):
    __tablename__ = "bank_match_batches"
    tenant: Mapped[str] = mapped_column(ForeignKey("workspaces.id"), primary_key=True)
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    evidence: Mapped[dict] = mapped_column(JSON)
    status: Mapped[str] = mapped_column(String(12))


class BankClaim(Base):
    __tablename__ = "bank_match_bank_claims"
    tenant: Mapped[str] = mapped_column(String(40), primary_key=True)
    reference: Mapped[str] = mapped_column(String(80), primary_key=True)
    batch_id: Mapped[str] = mapped_column(String(36), index=True)
    __table_args__ = (
        ForeignKeyConstraint(["tenant", "reference"], ["bank_rows.tenant", "bank_rows.reference"]),
        ForeignKeyConstraint(["tenant", "batch_id"], ["bank_match_batches.tenant", "bank_match_batches.id"]),
    )


class JournalClaim(Base):
    __tablename__ = "bank_match_journal_claims"
    tenant: Mapped[str] = mapped_column(String(40), primary_key=True)
    journal_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    batch_id: Mapped[str] = mapped_column(String(36), index=True)
    __table_args__ = (
        ForeignKeyConstraint(["tenant", "journal_id"], ["journals.tenant", "journals.id"]),
        ForeignKeyConstraint(["tenant", "batch_id"], ["bank_match_batches.tenant", "bank_match_batches.id"]),
    )


class MatchSelection(Input):
    bank_references: Annotated[list[Reference], Field(min_length=1, max_length=GROUP_LIMIT)]
    journal_ids: Annotated[list[UUID], Field(min_length=1, max_length=GROUP_LIMIT)]
    date_window_days: Annotated[int, Field(strict=True, ge=0, le=MAX_DATE_WINDOW)] = DATE_WINDOW
    allow_mixed_sign: Annotated[bool, Field(strict=True)] = False


class ReleaseMatch(Input):
    reason: Reference


def available_bank(tenant, *, foreign=None):
    legacy_groups = select(bank_feed.GroupedMatch.reference).where(bank_feed.GroupedMatch.tenant == tenant)
    claimed = select(BankClaim.reference).where(BankClaim.tenant == tenant)
    query = select(BankRow).where(
        BankRow.tenant == tenant, BankRow.matched_journal.is_(None),
        BankRow.reference.not_in(legacy_groups), BankRow.reference.not_in(claimed))
    if foreign is None:
        return query
    from .foreign_bank import Detail

    marked = select(Detail.reference).where(Detail.tenant == tenant)
    return query.where(BankRow.reference.in_(marked) if foreign else BankRow.reference.not_in(marked))


def journal_claimed(db, tenant, journal_id):
    if db.get(JournalClaim, (tenant, journal_id)) or db.get(bank_feed.GroupedMatch, (tenant, journal_id)):
        return True
    return db.scalar(select(BankRow.reference).where(BankRow.tenant == tenant,
                                                    BankRow.matched_journal == journal_id)) is not None


def available_cash(tenant):
    active = active_journals(tenant, date.max)
    legacy = select(BankRow.matched_journal).where(BankRow.tenant == tenant, BankRow.matched_journal.is_not(None))
    grouped = select(bank_feed.GroupedMatch.journal_id).where(bank_feed.GroupedMatch.tenant == tenant)
    claimed = select(JournalClaim.journal_id).where(JournalClaim.tenant == tenant)
    cash = func.sum(Line.debit - Line.credit)
    return (select(active.c.id, active.c.booked, cash.label("amount"))
            .join(Line, and_(Line.tenant == tenant, Line.journal_id == active.c.id))
            .where(Line.account == "1000", active.c.id.not_in(legacy), active.c.id.not_in(grouped),
                   active.c.id.not_in(claimed))
            .group_by(active.c.id, active.c.booked)).subquery()


def proposal(rows, journals, date_window, allow_mixed_sign):
    banks = [{"reference": row.reference, "booked": row.booked.isoformat(), "amount_minor": row.amount,
              "memo": row.memo} for row in sorted(rows, key=lambda row: row.reference)]
    cash = [{"journal_id": identifier, "booked": booked.isoformat(), "amount_minor": int(amount)}
            for identifier, booked, amount in sorted(journals)]
    bank_net = sum(row["amount_minor"] for row in banks)
    cash_net = sum(row["amount_minor"] for row in cash)
    residual = bank_net - cash_net
    mixed_sign = any(row["amount_minor"] > 0 for row in banks + cash) and any(
        row["amount_minor"] < 0 for row in banks + cash)
    days = [row.booked for row in rows] + [booked for _, booked, _ in journals]
    span = (max(days) - min(days)).days
    return {"bank_rows": banks, "cash_journals": cash, "currency": "INR", "residual_minor": residual,
            "bank_net_minor": bank_net, "cash_net_minor": cash_net, "mixed_sign": mixed_sign,
            "date_window_days": date_window, "allow_mixed_sign": allow_mixed_sign,
            "date_span_days": span, "confirmable": residual == 0,
            "reason": ("Fees, refunds and receipts can net to the same signed total" if mixed_sign
                       else "Equal signed cash and bank totals") if residual == 0
            else "Signed totals differ within the requested tolerance"}


def proposals(db, tenant, reference, tolerance, date_window=DATE_WINDOW, allow_mixed_sign=False):
    anchor = db.get(BankRow, (tenant, reference.casefold()))
    if anchor is None:
        raise ledger.LedgerError("Bank record not found", 404)
    available = available_bank(tenant, foreign=False)
    if db.scalar(available.where(BankRow.reference == anchor.reference)) is None:
        return {"proposals": [], "truncated": False}
    low = date.fromordinal(max(date.min.toordinal(), anchor.booked.toordinal() - date_window))
    high = date.fromordinal(min(date.max.toordinal(), anchor.booked.toordinal() + date_window))
    cash = available_cash(tenant)
    positive = anchor.amount > 0
    bank_query = available.where(BankRow.reference != anchor.reference, BankRow.booked.between(low, high), BankRow.amount != 0)
    cash_query = select(cash).where(cash.c.booked.between(low, high), cash.c.amount != 0)
    if not allow_mixed_sign:
        bank_query = bank_query.where(BankRow.amount > 0 if positive else BankRow.amount < 0)
        cash_query = cash_query.where(cash.c.amount > 0 if positive else cash.c.amount < 0)
    bank_candidates = list(db.scalars(bank_query.order_by(BankRow.booked, BankRow.reference).limit(ROW_LIMIT + 1)))
    cash_candidates = db.execute(cash_query
                                 .order_by(cash.c.booked, cash.c.id).limit(ROW_LIMIT + 1)).all()
    by_total = defaultdict(list)
    for size in range(1, GROUP_LIMIT + 1):
        for group in combinations(cash_candidates[:ROW_LIMIT], size):
            total = sum(int(item[2]) for item in group)
            if total:
                dates = [day for _, day, _ in group]
                by_total[total].append((min(dates), max(dates), group))
    totals = sorted(by_total)
    ties = defaultdict(int)

    def candidates():
        for size in range(GROUP_LIMIT):
            for extras in combinations(bank_candidates[:ROW_LIMIT], size):
                rows = (anchor, *extras)
                total = sum(row.amount for row in rows)
                if not total:
                    continue
                dates = [row.booked for row in rows]
                first, last = min(dates), max(dates)
                lower, upper = (max(1, total - tolerance), total + tolerance) if total > 0 else (
                    total - tolerance, min(-1, total + tolerance))
                for cash_total in totals[bisect_left(totals, lower):bisect_right(totals, upper)]:
                    for group_start, group_end, group in by_total[cash_total]:
                        span = (max(last, group_end) - min(first, group_start)).days
                        if span <= date_window:
                            score = (abs(total - cash_total), span, len(rows) + len(group))
                            ties[score] += 1
                            yield score, rows, group

    scored = nsmallest(RESULT_LIMIT + 1, candidates(), key=lambda match: match[0])
    return {"proposals": [proposal(rows, group, date_window, allow_mixed_sign) | {"ambiguous": ties[score] > 1}
                          for score, rows, group in scored[:RESULT_LIMIT]],
            "truncated": len(scored) > RESULT_LIMIT or max(len(bank_candidates), len(cash_candidates)) > ROW_LIMIT}


def inspect_selection(db, tenant, selection, *, foreign):
    references = {value.casefold() for value in selection.bank_references}
    journal_ids = {str(value) for value in selection.journal_ids}
    if len(references) != len(selection.bank_references) or len(journal_ids) != len(selection.journal_ids):
        raise ledger.LedgerError("Select distinct bank records and journals")
    rows = list(db.scalars(available_bank(tenant, foreign=foreign).where(BankRow.reference.in_(references))))
    cash = available_cash(tenant)
    journals = db.execute(select(cash).where(cash.c.id.in_(journal_ids))).all()
    if len(rows) != len(references) or len(journals) != len(journal_ids):
        raise ledger.LedgerError("The selected bank records or journals are unavailable", 409)
    evidence = proposal(rows, journals, selection.date_window_days, selection.allow_mixed_sign)
    if foreign:
        from .foreign_bank import group_evidence

        evidence["foreign"] = group_evidence(db, tenant, rows, journals)
    return evidence


def confirm(db, actor, selection, *, foreign=False, attach_evidence=None):
    ledger.require(actor, "approver")
    revision = ledger.lock_workspace(db, actor.tenant)
    evidence = inspect_selection(db, actor.tenant, selection, foreign=foreign)
    references = [row["reference"] for row in evidence["bank_rows"]]
    journal_ids = [row["journal_id"] for row in evidence["cash_journals"]]
    amounts = [row["amount_minor"] for row in evidence["bank_rows"] + evidence["cash_journals"]]
    if 0 in amounts or not evidence["bank_net_minor"] or (evidence["mixed_sign"] and not selection.allow_mixed_sign):
        raise ledger.LedgerError("Require nonzero amounts and explicitly allow mixed directions for a net settlement", 409)
    if (not evidence["confirmable"] or evidence["date_span_days"] > selection.date_window_days
            or (foreign and not evidence["foreign"]["confirmable"])):
        raise ledger.LedgerError("Selected cash totals must balance in each applicable currency within the date window", 409)
    batch = MatchBatch(tenant=actor.tenant, id=str(uuid4()), status="matched", evidence=evidence)
    db.add(batch)
    db.flush()
    if attach_evidence is not None:
        evidence = {**evidence, **attach_evidence(batch, evidence)}
        batch.evidence = evidence
    db.add_all(BankClaim(tenant=actor.tenant, reference=ref, batch_id=batch.id) for ref in sorted(references))
    db.add_all(JournalClaim(tenant=actor.tenant, journal_id=jid, batch_id=batch.id) for jid in sorted(journal_ids))
    ledger.audit(db, actor, revision, "bank_batch_matched", batch.id, evidence=evidence)
    return {"id": batch.id, "status": batch.status, "evidence": batch.evidence}


def require_batch(db, tenant, identifier):
    batch = db.get(MatchBatch, (tenant, identifier))
    if batch is None:
        raise ledger.LedgerError("Reconciliation batch not found", 404)
    return batch


def read_batch(db, tenant, identifier):
    batch = require_batch(db, tenant, identifier)
    return {"id": batch.id, "status": batch.status, "evidence": batch.evidence}


def release(db, actor, identifier, reason):
    ledger.require(actor, "approver")
    revision = ledger.lock_workspace(db, actor.tenant)
    batch = require_batch(db, actor.tenant, identifier)
    if batch.status != "matched":
        raise ledger.LedgerError("Reconciliation batch has already been released", 409)
    for claim in (BankClaim, JournalClaim):
        for row in db.scalars(select(claim).where(claim.tenant == actor.tenant, claim.batch_id == batch.id)):
            db.delete(row)
    batch.status = "released"
    ledger.audit(db, actor, revision, "bank_batch_released", batch.id, reason=reason)
    return {"id": batch.id, "status": batch.status, "evidence": batch.evidence}
