"""Versioned account budgets and deterministic invoice-based cash forecasts."""

from collections import defaultdict
from datetime import date, timedelta
from decimal import Decimal, ROUND_HALF_EVEN
from time import time
from typing import Annotated, Literal

from pydantic import Field, model_validator
from sqlalchemy import BigInteger, ForeignKey, Integer, JSON, String, and_, func, or_, select
from sqlalchemy.orm import Mapped, mapped_column

from . import cash_flow, ledger, subledger
from .models import Account, Base, Journal, Line, Workspace
from .schemas import Input, LIMIT, PostingDate

Scenario = Literal["base", "optimistic", "conservative"]
SCENARIOS = {"base": (10000, 0), "optimistic": (10000, -3), "conservative": (7500, 14)}


class BudgetVersion(Base):
    __tablename__ = "budget_versions"
    tenant: Mapped[str] = mapped_column(ForeignKey("workspaces.id"), primary_key=True)
    slug: Mapped[str] = mapped_column(String(60), primary_key=True)
    version: Mapped[int] = mapped_column(Integer, primary_key=True)
    definition: Mapped[dict] = mapped_column(JSON)
    author: Mapped[str] = mapped_column(String(80))
    created: Mapped[int] = mapped_column(BigInteger)


class BudgetLine(Input):
    account: cash_flow.AccountCode
    month: Annotated[int, Field(strict=True, ge=1, le=12)] | None = None
    amount_minor: Annotated[int, Field(strict=True, ge=-LIMIT, le=LIMIT)]


class Budget(Input):
    title: Annotated[str, Field(min_length=1, max_length=120)]
    year_start: PostingDate
    granularity: Literal["annual", "monthly"]
    lines: Annotated[list[BudgetLine], Field(min_length=1, max_length=1500)]

    @model_validator(mode="after")
    def valid_periods(self):
        if self.year_start.day != 1 or not 1901 <= self.year_start.year <= 9997:
            raise ValueError("Use the first day of the budget year")
        if any((line.month is not None) != (self.granularity == "monthly") for line in self.lines):
            raise ValueError("Monthly lines require a month index. Annual lines cover the complete year.")
        if len({(line.account, line.month) for line in self.lines}) != len(self.lines):
            raise ValueError("Enter one budget amount per account and month")
        return self


class SaveBudget(Input):
    expected_version: Annotated[int, Field(strict=True, ge=0)]
    definition: Budget


class Forecast(Input):
    as_of: date
    horizon_days: Annotated[int, Field(ge=1, le=180)] = 30
    scenario: Scenario = "base"
    policy_version: Annotated[int, Field(ge=1)] | None = None
    receipt_bps: Annotated[int, Field(ge=0, le=10000)] | None = None
    receipt_delay_days: Annotated[int, Field(ge=-30, le=90)] | None = None
    supplier_delay_days: Annotated[int, Field(ge=0, le=90)] = 0
    undated_days: Annotated[int, Field(ge=1, le=90)] = 14


def describe(row):
    return {"slug": row.slug, "version": row.version, "author": row.author, "created": row.created,
            **row.definition}


def budgets(db, tenant):
    return [describe(row) for row in db.scalars(select(BudgetVersion).where(BudgetVersion.tenant == tenant)
                                                  .order_by(BudgetVersion.created.desc(), BudgetVersion.slug,
                                                            BudgetVersion.version.desc()).limit(100))]


def save(db, actor, slug, data):
    ledger.require(actor, "preparer")
    revision = ledger.lock_workspace(db, actor.tenant)
    current = db.scalar(select(func.max(BudgetVersion.version)).where(
        BudgetVersion.tenant == actor.tenant, BudgetVersion.slug == slug)) or 0
    if current != data.expected_version:
        raise ledger.LedgerError("Reload this budget before saving another version", 409)
    chart = set(db.scalars(select(Account.code).where(Account.tenant == actor.tenant)))
    if any(item.account not in chart for item in data.definition.lines):
        raise ledger.LedgerError("Budget references an unknown company account")
    row = BudgetVersion(tenant=actor.tenant, slug=slug, version=current + 1,
                        definition=data.definition.model_dump(mode="json"), author=actor.name, created=int(time()))
    db.add(row)
    ledger.audit(db, actor, revision, "budget_version_saved", slug, version=row.version)
    return describe(row)


def add_months(value, months):
    year_delta, month = divmod(value.month - 1 + months, 12)
    return date(value.year + year_delta, month + 1, 1)


def variance(db, tenant, slug, version, month=None):
    row = db.get(BudgetVersion, (tenant, slug, version))
    if row is None:
        raise ledger.LedgerError("Budget version not found", 404)
    budget = Budget.model_validate(row.definition)
    if month is not None and (budget.granularity == "annual" or not 1 <= month <= 12):
        raise ledger.LedgerError("Select a month on a monthly budget")
    offset = month - 1 if month is not None else 0
    width = 1 if month is not None else 12
    start, until = add_months(budget.year_start, offset), add_months(budget.year_start, offset + width)
    previous, previous_until = add_months(start, -12), add_months(until, -12)
    planned = defaultdict(int)
    planned_months = defaultdict(list)
    for item in budget.lines:
        if month is None or item.month == month:
            planned[item.account] += item.amount_minor
            if item.month is not None:
                planned_months[item.account].append(item.month)

    actual, historical = defaultdict(int), defaultdict(int)
    evidence, prior_evidence = defaultdict(list), defaultdict(list)
    chart = {account.code: account for account in ledger.chart(db, tenant)}
    rows = db.execute(select(Line.account, Journal.booked, Journal.id,
                             func.sum(Line.debit - Line.credit).label("amount"))
        .join(Journal, and_(Journal.tenant == Line.tenant, Journal.id == Line.journal_id))
        .where(Line.tenant == tenant, or_(and_(Journal.booked >= start, Journal.booked < until),
                                        and_(Journal.booked >= previous, Journal.booked < previous_until)))
        .group_by(Line.account, Journal.booked, Journal.id)
        .order_by(Journal.booked, Journal.id, Line.account).limit(cash_flow.EVIDENCE_LIMIT + 1)).all()
    if len(rows) > cash_flow.EVIDENCE_LIMIT:
        raise ledger.LedgerError("Budget report exceeds the journal evidence limit", 422)
    for code, booked, journal_id, amount in rows:
        signed = int(amount) if chart[code].kind in ("asset", "expense") else -int(amount)
        balances, journal_paths = (actual, evidence) if booked >= start else (historical, prior_evidence)
        balances[code] += signed
        journal_paths[code].append({"journal_id": journal_id, "amount_minor": signed,
                                    "verification_path": f"/journals/{journal_id}/verification"})
    lines = []
    for code in sorted(planned.keys() | actual.keys() | historical.keys()):
        budget_minor = planned.get(code)
        difference = actual[code] - budget_minor if budget_minor is not None else None
        lines.append({"account": code, "name": chart[code].name, "kind": chart[code].kind, "budget_minor": budget_minor,
                      "budgeted_months": sorted(planned_months[code]), "actual_minor": actual[code],
                      "prior_year_actual_minor": historical[code], "variance_minor": difference,
                      "actual_evidence": evidence[code], "prior_evidence": prior_evidence[code]})
    return {"format": "fintessera.budget-variance/v1", "budget": slug, "version": row.version,
            "start": start.isoformat(), "end": (until - timedelta(days=1)).isoformat(),
            "prior_start": previous.isoformat(), "prior_end": (previous_until - timedelta(days=1)).isoformat(),
            "granularity": budget.granularity, "month": month,
            "currency": db.get(Workspace, tenant).currency, "minor_unit_digits": 2, "accounts": lines}


def forecast(db, tenant, request):
    if not 1900 <= request.as_of.year <= 9997:
        raise ledger.LedgerError("Select a supported forecast date")
    policy = cash_flow.select_policy(db, tenant, request.policy_version)
    receipts, delay = SCENARIOS[request.scenario]
    receipts = request.receipt_bps if request.receipt_bps is not None else receipts
    delay = request.receipt_delay_days if request.receipt_delay_days is not None else delay
    cutoff = request.as_of + timedelta(days=request.horizon_days)
    earliest = request.as_of + timedelta(days=1)
    opening_report = ledger.report(db, tenant, request.as_of)
    cash_codes = set(policy.rules["cash_accounts"])
    opening = sum(row["balance"] for row in opening_report["accounts"] if row["code"] in cash_codes)
    buckets = defaultdict(lambda: {"receipts_minor": 0, "payments_minor": 0})
    contributions = []
    excluded = {"receipts_minor": 0, "payments_minor": 0}
    invoices = db.execute(subledger.invoice_rows(tenant, request.as_of).limit(cash_flow.EVIDENCE_LIMIT + 1)).all()
    if len(invoices) > cash_flow.EVIDENCE_LIMIT:
        raise ledger.LedgerError("Forecast exceeds the invoice evidence limit", 422)
    for run, journal_id, booked, applied in invoices:
        invoice = subledger.invoice_summary(run, journal_id, booked, int(applied))
        outstanding = invoice["remaining"]
        if outstanding <= 0:
            continue
        incoming = invoice["direction"] == "sale"
        category = "receipts_minor" if incoming else "payments_minor"
        actual_due = date.fromisoformat(invoice["due"]) if "due" in invoice else None
        due = actual_due or (request.as_of + timedelta(days=request.undated_days))
        offset = delay if incoming else request.supplier_delay_days
        days_until = max((due - request.as_of).days + offset, 1)
        amount = (int((Decimal(outstanding) * receipts / 10000).quantize(Decimal("1"), rounding=ROUND_HALF_EVEN))
                  if incoming else outstanding)
        if days_until > request.horizon_days:
            excluded[category] += amount
            continue
        day = (earliest + timedelta(days=days_until - 1)).isoformat()
        buckets[day][category] += amount
        contributions.append({"journal_id": journal_id, "invoice_id": invoice["id"], "date": day,
                              "due": actual_due.isoformat() if actual_due else None, "kind": "receipt" if incoming else "payment",
                              "outstanding_minor": outstanding, "projected_minor": amount,
                              "verification_path": f"/journals/{journal_id}/verification"})
    daily, balance = [], opening
    for day, amounts in sorted(buckets.items()):
        balance += amounts["receipts_minor"] - amounts["payments_minor"]
        daily.append({"date": day, **amounts, "projected_cash_minor": balance})
    return {"format": "fintessera.cash-forecast/v1", "status": "projection", "scenario": request.scenario,
            "currency": opening_report["currency"], "minor_unit_digits": 2, "as_of": request.as_of.isoformat(),
            "through": cutoff.isoformat(), "cash_policy_version": policy.version, "opening_cash_minor": opening,
            "projected_closing_cash_minor": balance, "daily": daily, "invoices": contributions,
            "outside_horizon": excluded, "assumptions": {
                "receipt_bps": receipts, "receipt_delay_days": delay, "supplier_delay_days": request.supplier_delay_days,
                "undated_days": request.undated_days, "basis": "posted_open_invoices", "foreign_invoices": "posted_base_currency",
            }}
