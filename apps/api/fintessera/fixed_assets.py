"""Approval-controlled fixed assets and dated ledger reconciliation."""

from calendar import monthrange
from collections import defaultdict
from datetime import date, timedelta
from fractions import Fraction
from typing import Annotated, Literal
from uuid import uuid4

from pydantic import Field, model_validator
from sqlalchemy import Date, ForeignKey, ForeignKeyConstraint, Index, JSON, String, UniqueConstraint, and_, select
from sqlalchemy.orm import Mapped, aliased, mapped_column

from . import ledger
from .models import Account, Base, Journal, Line, Run
from .schemas import Amount, Input, JournalLine, LIMIT, PostingDate, Proposal, Reference

Code = Annotated[str, Field(pattern=r"^[a-z0-9][a-z0-9-]{0,39}$")]
AccountCode = Annotated[str, Field(pattern=r"^[0-9]{4}$")]
Name = Annotated[str, Field(min_length=1, max_length=120)]
Action = Literal["capitalize", "depreciate", "dispose", "retire"]


class Category(Base):
    __tablename__ = "asset_categories"
    tenant: Mapped[str] = mapped_column(ForeignKey("workspaces.id"), primary_key=True)
    code: Mapped[str] = mapped_column(String(40), primary_key=True)
    definition: Mapped[dict] = mapped_column(JSON)


class Asset(Base):
    __tablename__ = "fixed_assets"
    tenant: Mapped[str] = mapped_column(String(40), primary_key=True)
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    reference: Mapped[str] = mapped_column(String(80))
    category: Mapped[str] = mapped_column(String(40))
    booked: Mapped[date] = mapped_column(Date)
    definition: Mapped[dict] = mapped_column(JSON)
    __table_args__ = (
        UniqueConstraint("tenant", "reference"),
        ForeignKeyConstraint(["tenant", "category"], ["asset_categories.tenant", "asset_categories.code"]),
    )


class Operation(Base):
    __tablename__ = "asset_operations"
    tenant: Mapped[str] = mapped_column(String(40), primary_key=True)
    run_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    asset_id: Mapped[str] = mapped_column(String(36))
    __table_args__ = (
        ForeignKeyConstraint(["tenant", "run_id"], ["runs.tenant", "runs.id"]),
        ForeignKeyConstraint(["tenant", "asset_id"], ["fixed_assets.tenant", "fixed_assets.id"]),
        Index("ix_asset_operations_asset", "tenant", "asset_id"),
    )


class Transfer(Base):
    __tablename__ = "asset_transfers"
    tenant: Mapped[str] = mapped_column(String(40), primary_key=True)
    asset_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    reference: Mapped[str] = mapped_column(String(80), primary_key=True)
    booked: Mapped[date] = mapped_column(Date)
    location: Mapped[str] = mapped_column(String(120))
    __table_args__ = (
        ForeignKeyConstraint(["tenant", "asset_id"], ["fixed_assets.tenant", "fixed_assets.id"]),
    )


class CategoryInput(Input):
    code: Code
    name: Name
    cost: AccountCode
    accumulated: AccountCode
    depreciation: AccountCode
    disposal_loss: AccountCode
    disposal_gain: AccountCode


class AssetInput(Input):
    reference: Reference
    name: Name
    category: Code
    acquired: PostingDate
    available: PostingDate
    cost_minor: Annotated[int, Field(strict=True, gt=0, le=LIMIT)]
    residual_minor: Amount
    life_years: Annotated[int, Field(strict=True, ge=1, le=50)]
    method: Literal["straight_line", "reducing_balance"]
    annual_rate_bps: Annotated[int, Field(strict=True, ge=1, le=10000)] | None = None
    location: Name

    @model_validator(mode="after")
    def validate_policy(self):
        if not 1900 <= self.acquired.year <= self.available.year <= 9900 or self.available < self.acquired:
            raise ValueError("Use valid acquisition and in-service dates")
        if self.residual_minor > self.cost_minor:
            raise ValueError("Residual value cannot exceed acquisition cost")
        if (self.method == "reducing_balance") != (self.annual_rate_bps is not None):
            raise ValueError("Specify a rate only for reducing balance")
        return self


class Booking(Input):
    action: Action
    booked: PostingDate
    offset_account: AccountCode | None = None
    proceeds_minor: Amount = 0
    reference: Reference

    @model_validator(mode="after")
    def validate_offset(self):
        if self.action in ("capitalize", "dispose") and self.offset_account is None:
            raise ValueError("Select the funding or cash proceeds account")
        if self.action not in ("capitalize", "dispose") and self.offset_account is not None:
            raise ValueError("An offset account applies only to capitalization or disposal")
        if (self.action == "dispose") != bool(self.proceeds_minor):
            raise ValueError("Use disposal for positive proceeds and retirement for zero proceeds")
        return self


class TransferInput(Input):
    reference: Reference
    booked: PostingDate
    location: Name


def categories(db, tenant):
    return list(db.scalars(select(Category.definition).where(Category.tenant == tenant).order_by(Category.code)))


def control_codes(db, tenant):
    return {record[field] for record in categories(db, tenant) for field in ("cost", "accumulated")}


def asset_control_code(code):
    return "1500" <= code <= "1799"


def save_category(db, actor, data):
    from .credits import RESERVED
    from .fx import FX_ACCOUNTS

    ledger.require(actor, "preparer")
    revision = ledger.lock_workspace(db, actor.tenant)
    if db.get(Category, (actor.tenant, data.code)):
        raise ledger.LedgerError("Category already exists. Use a new category for different account mappings.", 409)
    codes = (data.cost, data.accumulated, data.depreciation, data.disposal_loss, data.disposal_gain)
    if not all(asset_control_code(code) for code in codes[:2]):
        raise ledger.LedgerError("Select asset control codes from 1500 to 1799")
    if len(set(codes)) != len(codes) or set(codes) & (RESERVED | set(FX_ACCOUNTS) | control_codes(db, actor.tenant)):
        raise ledger.LedgerError("Select distinct accounts outside other managed accounting controls")
    for code, kind, name, is_control in (
        (data.cost, "asset", "Asset cost", True), (data.accumulated, "asset", "Accumulated depreciation", True),
        (data.depreciation, "expense", "Depreciation expense", False),
        (data.disposal_loss, "expense", "Asset disposal loss", False),
        (data.disposal_gain, "revenue", "Asset disposal gain", False),
    ):
        account = db.get(Account, (actor.tenant, code))
        if is_control and account is not None:
            raise ledger.LedgerError("Use unused chart codes for dedicated asset control accounts", 409)
        if account is not None and account.kind != kind:
            raise ledger.LedgerError("An existing account has an incompatible classification")
        if account is None:
            db.add(Account(tenant=actor.tenant, code=code, kind=kind, name=f"{data.name} · {name}"[:120]))
    definition = data.model_dump(mode="json")
    db.add(Category(tenant=actor.tenant, code=data.code, definition=definition))
    ledger.audit(db, actor, revision, "asset_category_created", data.code)
    return definition


def register(db, actor, data):
    ledger.require(actor, "preparer")
    revision = ledger.lock_workspace(db, actor.tenant)
    if db.get(Category, (actor.tenant, data.category)) is None:
        raise ledger.LedgerError("Select a company asset category", 404)
    reference = data.reference.casefold()
    if db.scalar(select(Asset.id).where(Asset.tenant == actor.tenant, Asset.reference == reference)):
        raise ledger.LedgerError("Asset reference already exists", 409)
    asset = Asset(tenant=actor.tenant, id=str(uuid4()), reference=reference, category=data.category,
                  booked=data.acquired, definition=data.model_dump(mode="json"))
    db.add(asset)
    ledger.audit(db, actor, revision, "asset_registered", asset.id, reference=reference)
    return {"id": asset.id, **asset.definition}


def get_asset(db, tenant, identifier):
    asset = db.get(Asset, (tenant, identifier))
    if asset is None:
        raise ledger.LedgerError("Asset not found", 404)
    return asset


def anniversary(day, years):
    year = day.year + years
    return date(year, day.month, min(day.day, monthrange(year, day.month)[1]))


def schedule(policy):
    depreciable = policy.cost_minor - policy.residual_minor
    posted = 0
    rows = []
    for index in range(policy.life_years):
        start, exclusive_end = anniversary(policy.available, index), anniversary(policy.available, index + 1)
        remaining = depreciable - posted
        if index + 1 == policy.life_years:
            amount = remaining
        elif policy.method == "straight_line":
            amount = round(Fraction(depreciable * (index + 1), policy.life_years)) - posted
        else:
            amount = min(remaining, round(Fraction((policy.cost_minor - posted) * policy.annual_rate_bps, 10000)))
        posted += amount
        rows.append((start, exclusive_end, amount))
    return rows


def allowed_depreciation(policy, through):
    return sum(round(Fraction(amount * min(max((through - start).days + 1, 0), (end - start).days),
                              (end - start).days)) for start, end, amount in schedule(policy))


def history(db, asset, through):
    reversal = aliased(Journal)
    rows = db.execute(select(Run, Journal, reversal).select_from(Operation)
        .join(Run, and_(Run.tenant == Operation.tenant, Run.id == Operation.run_id))
        .join(Journal, and_(Journal.tenant == Run.tenant, Journal.run_id == Run.id))
        .outerjoin(reversal, and_(reversal.tenant == Journal.tenant, reversal.reversal_of == Journal.id,
                                  reversal.booked <= through))
        .where(Operation.tenant == asset.tenant, Operation.asset_id == asset.id, Journal.booked <= through)
        .order_by(Journal.booked, Journal.id))
    return [(run, journal, correction) for run, journal, correction in rows]


def amounts(asset, records):
    actions = [(run.evidence["booking"]["action"], run.evidence["amount_minor"])
               for run, _, reversal in records if reversal is None]
    capitalized = any(kind == "capitalize" for kind, _ in actions)
    disposed = any(kind in ("dispose", "retire") for kind, _ in actions)
    cost = asset.definition["cost_minor"] if capitalized and not disposed else 0
    accumulated = sum(amount for kind, amount in actions if kind == "depreciate") if cost else 0
    return ("disposed" if disposed else "active" if capitalized else "registered"), cost, accumulated


def latest_transfer(db, asset, through):
    return db.scalar(select(Transfer).where(Transfer.tenant == asset.tenant, Transfer.asset_id == asset.id,
                     Transfer.booked <= through).order_by(Transfer.booked.desc(), Transfer.reference).limit(1))


def activity_dates(records):
    return [entry.booked for _, journal, reversal in records for entry in (journal, reversal) if entry is not None]


def calculate(db, asset, data):
    policy = AssetInput.model_validate(asset.definition)
    category = db.get(Category, (asset.tenant, asset.category)).definition
    records = history(db, asset, date.max)
    transfer = latest_transfer(db, asset, date.max)
    latest = max([asset.booked, *activity_dates(records), *([transfer.booked] if transfer else [])])
    if data.booked < latest:
        raise ledger.LedgerError("Use a date on or after the last asset activity", 409)
    status, cost, accumulated = amounts(asset, records)
    if data.offset_account is not None:
        account = db.get(Account, (asset.tenant, data.offset_account))
        acceptable = {"asset", "liability"} if data.action == "capitalize" else {"asset"}
        if (account is None or account.kind not in acceptable or data.offset_account in
                control_codes(db, asset.tenant) | {"1100", "1200", "2000", "2100"}):
            raise ledger.LedgerError("Select an eligible company funding or proceeds account")

    def debit(code, amount):
        return JournalLine(account=code, debit=amount)

    def credit(code, amount):
        return JournalLine(account=code, credit=amount)

    if data.action == "capitalize":
        if status != "registered":
            raise ledger.LedgerError("Asset is already capitalized or disposed", 409)
        if data.booked > policy.available and not records:
            raise ledger.LedgerError("Book initial capitalization no later than the in-service date")
        amount = policy.cost_minor
        lines = [debit(category["cost"], amount), credit(data.offset_account, amount)]
    else:
        if status != "active" or data.booked < policy.available:
            raise ledger.LedgerError("Use an in-service, capitalized asset", 409)
        due = allowed_depreciation(policy, data.booked) - accumulated
        if data.action == "depreciate":
            if due <= 0:
                raise ledger.LedgerError("No additional depreciation is due on that date", 409)
            amount = due
            lines = [debit(category["depreciation"], amount), credit(category["accumulated"], amount)]
        else:
            if due > 0:
                raise ledger.LedgerError("Post depreciation through the disposal date before retiring the asset", 409)
            amount = data.proceeds_minor
            lines = [credit(category["cost"], cost)]
            if accumulated:
                lines.append(debit(category["accumulated"], accumulated))
            if amount:
                lines.append(debit(data.offset_account, amount))
            gain = amount - (cost - accumulated)
            if gain > 0:
                lines.append(credit(category["disposal_gain"], gain))
            elif gain < 0:
                lines.append(debit(category["disposal_loss"], -gain))
    if sum(line.debit for line in lines) > LIMIT:
        raise ledger.LedgerError("Asset journal exceeds the transaction limit")
    evidence_digest = ledger.digest([asset.definition, data.model_dump(mode="json")])
    return Proposal(booked=data.booked, memo=f"Asset {data.action} · {asset.definition['reference'][:65]} · {evidence_digest}",
                    lines=lines), amount


def prepare(db, actor, identifier, data):
    ledger.require(actor, "preparer")
    ledger.lock_workspace(db, actor.tenant)
    asset = get_asset(db, actor.tenant, identifier)
    pending = db.scalar(select(Operation.run_id).join(Run, and_(Run.tenant == Operation.tenant,
                       Run.id == Operation.run_id)).where(Operation.tenant == actor.tenant,
                       Operation.asset_id == asset.id, Run.status.in_(("pending", "approved"))).limit(1))
    if pending is not None:
        raise ledger.LedgerError("Review or cancel the existing asset proposal before preparing another", 409)
    proposal, amount = calculate(db, asset, data)
    source = f"asset:{asset.id}:{data.reference.casefold()}"
    run = ledger.prepare(db, actor, source, proposal, {
        "kind": "fixed_asset", "asset_id": asset.id, "booking": data.model_dump(mode="json"), "amount_minor": amount,
    })
    db.flush()
    db.add(Operation(tenant=actor.tenant, run_id=run.id, asset_id=asset.id))
    return run


def validate_posting(db, run, proposal):
    if run.evidence.get("kind") == "fixed_asset":
        link = db.get(Operation, (run.tenant, run.id))
        if link is None or link.asset_id != run.evidence["asset_id"]:
            raise ledger.LedgerError("Missing asset proposal link", 409)
        expected, amount = calculate(db, get_asset(db, run.tenant, link.asset_id),
                                     Booking.model_validate(run.evidence["booking"]))
        if proposal != expected or amount != run.evidence["amount_minor"]:
            raise ledger.LedgerError("Asset state changed after the proposal was prepared", 409)
    elif run.reversal_of:
        original = db.get(Journal, (run.tenant, run.reversal_of))
        link = db.get(Operation, (run.tenant, original.run_id))
        if link is None:
            return
        asset = get_asset(db, run.tenant, link.asset_id)
        records = history(db, asset, date.max)
        transfer = latest_transfer(db, asset, date.max)
        # Reversing an asset journal must unwind the latest active accounting action.
        active = [(item, journal) for item, journal, correction in records if correction is None]
        order = {"capitalize": 0, "depreciate": 1, "dispose": 2, "retire": 2}
        if not active:
            raise ledger.LedgerError("The asset journal is already reversed", 409)
        last_run, last = max(active, key=lambda item: (item[1].booked, order[item[0].evidence["booking"]["action"]]))
        if (last.id != original.id or proposal.booked < max(activity_dates(records))
                or (transfer and (proposal.booked < transfer.booked
                                  or last_run.evidence["booking"]["action"] == "capitalize"))):
            raise ledger.LedgerError("Reverse later asset movements before reversing this entry", 409)


def require_bookkeeping_path(db, tenant, proposal, evidence, reversal_of):
    if reversal_of or evidence.get("kind") == "fixed_asset":
        return
    relevant = {line.account for line in proposal.lines if asset_control_code(line.account)}
    if relevant and relevant & control_codes(db, tenant):
        raise ledger.LedgerError("Use the fixed asset workflow for dedicated asset control accounts", 409)


def transfer(db, actor, identifier, data):
    ledger.require(actor, "preparer")
    revision = ledger.lock_workspace(db, actor.tenant)
    asset = get_asset(db, actor.tenant, identifier)
    ledger.check_period(db, actor.tenant, data.booked)
    records = history(db, asset, date.max)
    latest = latest_transfer(db, asset, date.max)
    if (amounts(asset, records)[0] != "active" or data.booked < max(activity_dates(records), default=asset.booked)
            or (latest and data.booked <= latest.booked)):
        raise ledger.LedgerError("Transfers require an active asset and a date after previous location changes", 409)
    reference = data.reference.casefold()
    if db.get(Transfer, (actor.tenant, asset.id, reference)):
        raise ledger.LedgerError("Transfer reference already exists", 409)
    db.add(Transfer(tenant=actor.tenant, asset_id=asset.id, reference=reference,
                    booked=data.booked, location=data.location))
    ledger.audit(db, actor, revision, "asset_transferred", asset.id, booked=data.booked.isoformat(),
                 reference=reference, location=data.location)
    return {"id": asset.id, **data.model_dump(mode="json")}


def describe(db, asset, through):
    records = history(db, asset, through)
    status, cost, accumulated = amounts(asset, records)
    location = latest_transfer(db, asset, through)
    return {"id": asset.id, **asset.definition, "location": location.location if location else asset.definition["location"],
            "status": status, "capitalized_minor": cost, "accumulated_minor": accumulated,
            "book_value_minor": cost - accumulated,
            "journals": [{"action": run.evidence["booking"]["action"], "id": journal.id,
                          "booked": journal.booked.isoformat(), "reversal_id": reversal.id if reversal else None,
                          "verification_path": f"/journals/{journal.id}/verification"}
                         for run, journal, reversal in records]}


def asset_schedule(db, tenant, identifier, through):
    asset = get_asset(db, tenant, identifier)
    policy = AssetInput.model_validate(asset.definition)
    detail = describe(db, asset, through)
    allowed = allowed_depreciation(policy, through)
    return {"asset": detail, "currency": "INR", "minor_unit_digits": 2, "through": through.isoformat(),
            "depreciation_due_minor": allowed - detail["accumulated_minor"] if detail["status"] == "active" else 0,
            "projected_schedule": [{"start": start.isoformat(), "end": (end - timedelta(days=1)).isoformat(),
                                    "planned_minor": amount} for start, end, amount in schedule(policy)]}


def report(db, tenant, through):
    assets = db.scalars(select(Asset).where(Asset.tenant == tenant, Asset.booked <= through)
                        .order_by(Asset.reference).limit(251)).all()
    if len(assets) > 250:
        raise ledger.LedgerError("Fixed asset report exceeds the 250-asset evidence limit", 422)
    items = [describe(db, asset, through) for asset in assets]
    by_category = {entry["code"]: entry for entry in categories(db, tenant)}
    expected = defaultdict(int, {code: 0 for category in by_category.values()
                                for code in (category["cost"], category["accumulated"])})
    for item in items:
        category = by_category[item["category"]]
        expected[category["cost"]] += item["capitalized_minor"]
        expected[category["accumulated"]] -= item["accumulated_minor"]
    observed = {account["code"]: account["balance"] for account in ledger.report(db, tenant, through)["accounts"]}
    controls = [{"account": code, "register_minor": amount, "ledger_minor": observed.get(code, 0),
                 "difference_minor": observed.get(code, 0) - amount} for code, amount in sorted(expected.items())]
    return {"format": "fintessera.fixed-assets/v1", "currency": "INR", "minor_unit_digits": 2,
            "through": through.isoformat(), "assets": items, "controls": controls,
            "status": "difference" if any(item["difference_minor"] for item in controls) else "matched"}
