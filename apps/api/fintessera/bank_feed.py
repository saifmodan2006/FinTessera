"""OFX 2.x banking import and reviewable two-journal cash matches."""

from datetime import date, datetime
from itertools import combinations
import re
from uuid import UUID
from xml.etree import ElementTree

from pydantic import model_validator
from sqlalchemy import ForeignKey, ForeignKeyConstraint, String, select
from sqlalchemy.orm import Mapped, mapped_column

from .ledger import LedgerError, audit, digest, lock_workspace, require
from .models import BankRow, Base
from .schemas import Input, to_minor


class OfxFeed(Base):
    __tablename__ = "ofx_feeds"
    tenant: Mapped[str] = mapped_column(ForeignKey("workspaces.id"), primary_key=True)
    fingerprint: Mapped[str] = mapped_column(String(64))


class GroupedMatch(Base):
    __tablename__ = "bank_grouped_matches"
    tenant: Mapped[str] = mapped_column(String(40), primary_key=True)
    journal_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    reference: Mapped[str] = mapped_column(String(80), index=True)
    __table_args__ = (
        ForeignKeyConstraint(["tenant", "journal_id"], ["journals.tenant", "journals.id"]),
        ForeignKeyConstraint(["tenant", "reference"], ["bank_rows.tenant", "bank_rows.reference"]),
    )


class GroupSelection(Input):
    journal_ids: tuple[UUID, UUID]

    @model_validator(mode="after")
    def distinct(self):
        if len(set(self.journal_ids)) != 2:
            raise ValueError("Select two different posted journals")
        return self


def parse_ofx(raw):
    try:
        text = raw.decode("utf-8-sig")
        # Only bounded plain XML is accepted. DTD and entity declarations are unnecessary here.
        if "<!" in text or "\x00" in text:
            raise ValueError
        root = ElementTree.fromstring(text)
        statements = root.findall("./BANKMSGSRSV1/STMTTRNRS/STMTRS")
        if root.tag != "OFX" or len(statements) != 1:
            raise ValueError
        if root.findtext("./BANKMSGSRSV1/STMTTRNRS/STATUS/CODE", "0") != "0":
            raise ValueError
        statement = statements[0]
        if statement.findtext("./CURDEF") != "INR":
            raise ValueError
        bank = statement.findtext("./BANKACCTFROM/BANKID")
        account = statement.findtext("./BANKACCTFROM/ACCTID")
        if not bank or not account or len(bank) > 128 or len(account) > 128:
            raise ValueError
        fingerprint = digest([bank, account])
        rows = []
        for row in statement.findall("./BANKTRANLIST/STMTTRN"):
            if len(rows) >= 500 or any(row.find(tag) is not None for tag in
                                      ("CORRECTFITID", "CORRECTACTION", "REVERSALFITID", "CURRENCY", "ORIGCURRENCY")):
                raise ValueError
            identifier = row.findtext("./FITID", "").strip()
            timestamp = row.findtext("./DTPOSTED", "")
            if (not 1 <= len(identifier) <= 255
                    or not re.fullmatch(r"[0-9]{8}(?:[0-9]{6}(?:\.[0-9]{1,3})?(?:\[[+-]?[0-9]{1,2}(?:\.[0-9]+)?(?::[A-Za-z0-9]+)?\])?)?", timestamp)):
                raise ValueError
            posting_day = datetime.strptime(timestamp[:8], "%Y%m%d").date()
            amount = to_minor(row.findtext("./TRNAMT", "").strip())
            memo = (row.findtext("./MEMO") or row.findtext("./NAME") or "").strip()
            if len(memo) > 160:
                raise ValueError
            rows.append((f"ofx:{digest([fingerprint, identifier])}", posting_day, amount, memo))
        if not rows:
            raise ValueError
    except (ValueError, ElementTree.ParseError):
        raise LedgerError("Use a UTF-8 OFX 2.x statement for one INR account with standard signed transactions") from None
    return fingerprint, rows


def import_ofx(db, actor, raw):
    from .documents import persist_bank_rows

    require(actor, "preparer")
    fingerprint, rows = parse_ofx(raw)
    revision = lock_workspace(db, actor.tenant)
    feed = db.get(OfxFeed, actor.tenant)
    if feed is not None and feed.fingerprint != fingerprint:
        raise LedgerError("This workspace is already bound to another OFX account", 409)
    if feed is None:
        db.add(OfxFeed(tenant=actor.tenant, fingerprint=fingerprint))
    return persist_bank_rows(db, actor, raw, rows, revision)


def linked_journals(db, tenant, reference):
    from .bank_reconciliation import BankClaim, JournalClaim

    claim = db.get(BankClaim, (tenant, reference))
    if claim:
        return list(db.scalars(select(JournalClaim.journal_id).where(
            JournalClaim.tenant == tenant, JournalClaim.batch_id == claim.batch_id).order_by(JournalClaim.journal_id)))
    return list(db.scalars(select(GroupedMatch.journal_id).where(
        GroupedMatch.tenant == tenant, GroupedMatch.reference == reference).order_by(GroupedMatch.journal_id)))


def unused_cash(db, row, exact):
    from .bank_reconciliation import available_cash
    from .foreign_bank import Detail

    if db.get(Detail, (row.tenant, row.reference)) is not None:
        return []

    cash = available_cash(row.tenant)
    amount = cash.c.amount
    low = max(date.min.toordinal(), row.booked.toordinal() - 3)
    high = min(date.max.toordinal(), row.booked.toordinal() + 3)
    appropriate = amount == row.amount if exact else (
        (amount > 0) & (amount < row.amount) if row.amount > 0 else (amount < 0) & (amount > row.amount))
    return db.execute(
        select(cash).where(appropriate, cash.c.booked.between(date.fromordinal(low), date.fromordinal(high)))
        .order_by(cash.c.booked, cash.c.id).limit(20 if exact else 40)).all()


def proposals(db, row):
    possible = []
    for first, second in combinations(unused_cash(db, row, False), 2):
        if first[2] + second[2] == row.amount:
            possible.append({"journal_ids": [first[0], second[0]], "amount": row.amount,
                             "reason": "Two signed cash journals sum to this bank amount within three days"})
            if len(possible) == 20:
                break
    return possible


def confirm_group(db, actor, reference, selection):
    require(actor, "approver")
    revision = lock_workspace(db, actor.tenant)
    row = db.get(BankRow, (actor.tenant, reference.casefold()))
    if row is None:
        raise LedgerError("Bank record not found", 404)
    if row.matched_journal or linked_journals(db, actor.tenant, row.reference):
        raise LedgerError("The bank record has already been matched", 409)
    requested = {str(value) for value in selection.journal_ids}
    if not any(set(item["journal_ids"]) == requested for item in proposals(db, row)):
        raise LedgerError("This journal group is no longer available", 409)
    for jid in requested:
        db.add(GroupedMatch(tenant=actor.tenant, journal_id=jid, reference=row.reference))
    audit(db, actor, revision, "bank_group_matched", row.reference, journal_ids=sorted(requested))
    return {"reference": row.reference, "journal_ids": sorted(requested), "status": "Matched"}


def release_legacy(db, actor, reference, reason):
    from .bank_reconciliation import BankClaim

    require(actor, "approver")
    revision = lock_workspace(db, actor.tenant)
    row = db.get(BankRow, (actor.tenant, reference.casefold()))
    if row is None:
        raise LedgerError("Bank record not found", 404)
    if db.get(BankClaim, (actor.tenant, row.reference)):
        raise LedgerError("Release the complete reconciliation batch", 409)
    groups = list(db.scalars(select(GroupedMatch).where(
        GroupedMatch.tenant == actor.tenant, GroupedMatch.reference == row.reference)))
    ids = [claim.journal_id for claim in groups]
    if row.matched_journal:
        ids.append(row.matched_journal)
    if not ids:
        raise LedgerError("The bank record has no active match to release", 409)
    for claim in groups:
        db.delete(claim)
    row.matched_journal = None
    audit(db, actor, revision, "bank_match_released", row.reference, journal_ids=sorted(ids), reason=reason)
    return {"reference": row.reference, "journal_ids": sorted(ids), "status": "Released"}
