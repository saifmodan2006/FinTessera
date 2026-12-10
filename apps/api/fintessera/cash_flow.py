"""Evidence-backed direct-method cash flow in company base currency."""

from collections import defaultdict
from datetime import date
from itertools import groupby
from time import time
from typing import Annotated, Literal
from uuid import UUID

from pydantic import Field, model_validator
from sqlalchemy import BigInteger, ForeignKey, Integer, JSON, String, and_, func, select
from sqlalchemy.orm import Mapped, mapped_column

from . import ledger
from .models import Account, Base, Journal, Line, Workspace
from .schemas import Input

Activity = Literal["operating", "investing", "financing"]
AccountCode = Annotated[str, Field(pattern=r"^[0-9]{4}$")]
ACTIVITIES = ("operating", "investing", "financing")
EVIDENCE_LIMIT = 10000


class Policy(Base):
    __tablename__ = "cash_flow_policies"
    tenant: Mapped[str] = mapped_column(ForeignKey("workspaces.id"), primary_key=True)
    version: Mapped[int] = mapped_column(Integer, primary_key=True)
    rules: Mapped[dict] = mapped_column(JSON)
    author: Mapped[str] = mapped_column(String(80))
    created: Mapped[int] = mapped_column(BigInteger)


class Rules(Input):
    cash_accounts: Annotated[list[AccountCode], Field(min_length=1, max_length=40)]
    account_activity: Annotated[dict[AccountCode, Activity], Field(max_length=300)] = Field(default_factory=dict)
    journal_activity: Annotated[dict[UUID, Activity], Field(max_length=300)] = Field(default_factory=dict)

    @model_validator(mode="after")
    def disjoint(self):
        codes = set(self.cash_accounts)
        if len(codes) != len(self.cash_accounts) or codes.intersection(self.account_activity):
            raise ValueError("List unique cash accounts separately from classification accounts")
        return self


class SavePolicy(Input):
    expected_version: Annotated[int, Field(strict=True, ge=0)]
    rules: Rules


def describe(row):
    return {"version": row.version, "rules": row.rules, "author": row.author, "created": row.created}


def history(db, tenant):
    return [describe(row) for row in db.scalars(select(Policy).where(Policy.tenant == tenant)
                                                  .order_by(Policy.version.desc()).limit(100))]


def save(db, actor, data):
    ledger.require(actor, "preparer")
    revision = ledger.lock_workspace(db, actor.tenant)
    current = db.scalar(select(func.max(Policy.version)).where(Policy.tenant == actor.tenant)) or 0
    if current != data.expected_version:
        raise ledger.LedgerError("Reload the latest cash flow policy before saving", 409)
    rules = data.rules.model_dump(mode="json")
    cash = set(rules["cash_accounts"])
    chart = {row.code: row.kind for row in db.scalars(select(Account).where(Account.tenant == actor.tenant))}
    if any(chart.get(code) != "asset" for code in cash):
        raise ledger.LedgerError("Cash and cash equivalents must be existing company asset accounts")
    if not rules["account_activity"].keys() <= chart.keys():
        raise ledger.LedgerError("Classification references an unknown company account")
    journal_ids = set(rules["journal_activity"])
    if journal_ids:
        allowed = set(db.scalars(select(Journal.id).join(
            Line, and_(Line.tenant == Journal.tenant, Line.journal_id == Journal.id)
        ).where(Journal.tenant == actor.tenant, Journal.id.in_(journal_ids),
                Journal.reversal_of.is_(None), Line.account.in_(cash)).distinct()))
        if journal_ids != allowed:
            raise ledger.LedgerError("Overrides require original posted company journals involving cash")
    row = Policy(tenant=actor.tenant, version=current + 1, rules=rules, author=actor.name, created=int(time()))
    db.add(row)
    ledger.audit(db, actor, revision, "cash_flow_policy_saved", str(row.version), digest=ledger.digest(rules))
    return describe(row)


def source_rows(db, tenant, start, end, cash):
    has_cash = select(Line.journal_id).where(Line.tenant == tenant, Line.account.in_(cash))
    closing = (select(func.coalesce(func.sum(Line.debit - Line.credit), 0)).join(
        Journal, and_(Journal.tenant == Line.tenant, Journal.id == Line.journal_id)
    ).where(Line.tenant == tenant, Journal.booked <= end, Line.account.in_(cash)).correlate(None).scalar_subquery())
    rows = db.execute(select(Journal.id, Journal.booked, Journal.reversal_of,
                             Line.account, Line.debit, Line.credit, closing.label("closing"))
        .join(Line, and_(Line.tenant == Journal.tenant, Line.journal_id == Journal.id))
        .where(Journal.tenant == tenant, Journal.booked <= end, Journal.id.in_(has_cash),
               (Journal.booked >= start) | Line.account.in_(cash))
        .order_by(Journal.booked, Journal.id, Line.position).limit(EVIDENCE_LIMIT + 1)).all()
    if len(rows) > EVIDENCE_LIMIT:
        raise ledger.LedgerError("Cash flow window exceeds the journal evidence limit", 422)
    return rows


def select_policy(db, tenant, version):
    if version is None:
        policy = db.scalar(select(Policy).where(Policy.tenant == tenant).order_by(Policy.version.desc()).limit(1))
    else:
        policy = db.get(Policy, (tenant, version))
    if policy is None:
        raise ledger.LedgerError("Save a cash flow classification policy before running the report", 404)
    return policy


def statement(db, tenant, start: date, end: date, version: int | None = None):
    if start > end or (end - start).days > 365:
        raise ledger.LedgerError("Select a cash flow window of up to 366 days")
    policy = select_policy(db, tenant, version)
    cash = set(policy.rules["cash_accounts"])
    mappings = policy.rules["account_activity"]
    overrides = policy.rules["journal_activity"]
    totals = dict.fromkeys(ACTIVITIES, 0)
    opening, movements, exceptions = [], [], []
    rows = source_rows(db, tenant, start, end, cash)
    for (identifier, booked, reversal), journal_lines in groupby(rows, key=lambda row: (row.id, row.booked, row.reversal_of)):
        cash_by_account, other_by_account = defaultdict(int), defaultdict(int)
        for row in journal_lines:
            balances = cash_by_account if row.account in cash else other_by_account
            balances[row.account] += row.debit - row.credit
        cash_net = sum(cash_by_account.values())
        entry = {"journal_id": identifier, "booked": booked.isoformat(), "amount_minor": cash_net,
                 "cash_accounts": dict(cash_by_account), "reversal_of": reversal,
                 "verification_path": f"/journals/{identifier}/verification"}
        if booked < start:
            opening.append(entry)
            continue
        other = {code for code, amount in other_by_account.items() if amount}
        activity = overrides.get(reversal or identifier)
        offset = min(sum(max(0, value) for value in cash_by_account.values()),
                     -sum(min(0, value) for value in cash_by_account.values()))
        if not other and offset and not cash_net:
            movements.append({**entry, "activity": "internal_transfer", "classification": "cash_accounts",
                              "transfer_minor": offset})
            continue
        categories = {mappings.get(code) for code in other}
        # Opposing cash book movements with external lines may be unrelated
        # receipts and disbursements. Flag them for explicit journal review.
        if activity and not offset:
            source = "journal"
        elif cash_net and not offset and len(categories) == 1 and None not in categories:
            activity, source = next(iter(categories)), "account"
        else:
            reason = "mixed_cash_movements" if offset else "unmapped_or_mixed_counter_accounts"
            if not cash_net and not other:
                continue
            exceptions.append({**entry, "reason": reason, "counter_accounts": sorted(other)})
            continue
        totals[activity] += cash_net
        movements.append({**entry, "activity": activity, "classification": source})

    opening_minor = sum(item["amount_minor"] for item in opening)
    unclassified_minor = sum(item["amount_minor"] for item in exceptions)
    net_minor = sum(totals.values()) + unclassified_minor
    closing_minor = int(rows[0].closing) if rows else 0
    if opening_minor + net_minor != closing_minor:
        raise ledger.LedgerError("Cash flow journal evidence could not be reconciled", 409)
    return {"format": "fintessera.cash-flow/v1", "method": "direct", "start": start.isoformat(), "end": end.isoformat(),
            "currency": db.get(Workspace, tenant).currency, "minor_unit_digits": 2, "policy_version": policy.version,
            "opening_cash_minor": opening_minor, "closing_cash_minor": closing_minor, "net_movement_minor": net_minor,
            "activity_minor": totals, "unclassified_minor": unclassified_minor, "opening_evidence": opening,
            "movements": movements, "exceptions": exceptions, "status": "needs_review" if exceptions else "reconciled"}
