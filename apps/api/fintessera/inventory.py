"""Perpetual moving weighted-average stock valuation in INR paise."""

from collections import defaultdict
from datetime import date
from fractions import Fraction
from typing import Annotated, Literal
from uuid import UUID

from pydantic import Field, model_validator
from sqlalchemy import BigInteger, Date, ForeignKey, ForeignKeyConstraint, Index, JSON, String, UniqueConstraint, and_, select
from sqlalchemy.orm import Mapped, mapped_column

from . import ledger
from .models import Account, Base, Run
from .schemas import Amount, Input, JournalLine, LIMIT, PostingDate, Proposal, Reference

Code = Annotated[str, Field(pattern=r"^[a-z0-9][a-z0-9-]{0,39}$")]
AccountCode = Annotated[str, Field(pattern=r"^[0-9]{4}$")]
Name = Annotated[str, Field(min_length=1, max_length=120)]
Quantity = Annotated[int, Field(strict=True, gt=0, le=1_000_000_000)]
Action = Literal["opening", "purchase", "issue", "purchase_return", "sales_return", "adjust_in", "adjust_out"]
DRAFTS = ("pending", "approved")


class Product(Base):
    __tablename__ = "inventory_products"
    tenant: Mapped[str] = mapped_column(ForeignKey("workspaces.id"), primary_key=True)
    sku: Mapped[str] = mapped_column(String(40), primary_key=True)
    control: Mapped[str] = mapped_column(String(20))
    definition: Mapped[dict] = mapped_column(JSON)
    __table_args__ = (UniqueConstraint("tenant", "control"),
                      ForeignKeyConstraint(["tenant", "control"], ["accounts.tenant", "accounts.code"]))


class Warehouse(Base):
    __tablename__ = "inventory_warehouses"
    tenant: Mapped[str] = mapped_column(ForeignKey("workspaces.id"), primary_key=True)
    code: Mapped[str] = mapped_column(String(40), primary_key=True)
    name: Mapped[str] = mapped_column(String(120))


class DraftLink(Base):
    __tablename__ = "inventory_proposals"
    tenant: Mapped[str] = mapped_column(String(40), primary_key=True)
    run_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    sku: Mapped[str] = mapped_column(String(40))
    __table_args__ = (ForeignKeyConstraint(["tenant", "run_id"], ["runs.tenant", "runs.id"]),
                      ForeignKeyConstraint(["tenant", "sku"], ["inventory_products.tenant", "inventory_products.sku"]),
                      Index("ix_inventory_proposals_product", "tenant", "sku"))


class StockEntry(Base):
    __tablename__ = "inventory_entries"
    tenant: Mapped[str] = mapped_column(String(40), primary_key=True)
    revision: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    sku: Mapped[str] = mapped_column(String(40))
    warehouse: Mapped[str] = mapped_column(String(40))
    destination: Mapped[str | None] = mapped_column(String(40))
    reference: Mapped[str] = mapped_column(String(100))
    booked: Mapped[date] = mapped_column(Date)
    action: Mapped[str] = mapped_column(String(20))
    quantity_delta: Mapped[int] = mapped_column(BigInteger)
    value_delta: Mapped[int] = mapped_column(BigInteger)
    offset_minor: Mapped[int] = mapped_column(BigInteger)
    source_journal: Mapped[str | None] = mapped_column(String(36))
    journal_id: Mapped[str | None] = mapped_column(String(36))
    reversal_of: Mapped[str | None] = mapped_column(String(36))
    __table_args__ = (
        UniqueConstraint("tenant", "sku", "reference"), UniqueConstraint("tenant", "journal_id"),
        ForeignKeyConstraint(["tenant", "sku"], ["inventory_products.tenant", "inventory_products.sku"]),
        ForeignKeyConstraint(["tenant", "warehouse"], ["inventory_warehouses.tenant", "inventory_warehouses.code"]),
        ForeignKeyConstraint(["tenant", "destination"], ["inventory_warehouses.tenant", "inventory_warehouses.code"]),
        ForeignKeyConstraint(["tenant", "journal_id"], ["journals.tenant", "journals.id"]),
        ForeignKeyConstraint(["tenant", "source_journal"], ["journals.tenant", "journals.id"]),
        ForeignKeyConstraint(["tenant", "reversal_of"], ["journals.tenant", "journals.id"]),
        Index("ix_inventory_entries_product_date", "tenant", "sku", "booked"),
    )


class ProductInput(Input):
    sku: Code
    name: Name
    unit: Annotated[str, Field(min_length=1, max_length=20)]
    quantity_digits: Annotated[int, Field(strict=True, ge=0, le=6)]
    control: AccountCode
    cogs: AccountCode
    variance: AccountCode


class WarehouseInput(Input):
    code: Code
    name: Name


class Movement(Input):
    action: Action
    warehouse: Code
    quantity_units: Quantity
    booked: PostingDate
    reference: Reference
    amount_minor: Amount = 0
    offset_account: AccountCode | None = None
    source_journal: UUID | None = None

    @model_validator(mode="after")
    def evidence(self):
        if (self.action in ("opening", "purchase", "adjust_in")) != bool(self.amount_minor):
            raise ValueError("Supply a positive receipt amount only for opening, purchase or inbound adjustment")
        if (self.action in ("opening", "purchase", "purchase_return")) != bool(self.offset_account):
            raise ValueError("Supply the offset account only for opening, purchase or purchase return")
        if (self.action in ("purchase_return", "sales_return")) != bool(self.source_journal):
            raise ValueError("Inventory returns require the original inventory journal")
        return self


class TransferInput(Input):
    warehouse: Code
    destination: Code
    quantity_units: Quantity
    booked: PostingDate
    reference: Reference


def control_code(code):
    return "1300" <= code <= "1499"


def require_bookkeeping_path(db, tenant, proposal, evidence, reversal_of):
    if reversal_of or evidence.get("kind") == "inventory":
        return
    codes = {line.account for line in proposal.lines if control_code(line.account)}
    if codes and db.scalar(select(Product.sku).where(Product.tenant == tenant, Product.control.in_(codes)).limit(1)):
        raise ledger.LedgerError("Use inventory movements for dedicated stock control accounts", 409)


def catalog(db, tenant):
    products = list(db.scalars(select(Product.definition).where(Product.tenant == tenant).order_by(Product.sku).limit(250)))
    warehouses = [{"code": row.code, "name": row.name} for row in db.scalars(select(Warehouse).where(
        Warehouse.tenant == tenant).order_by(Warehouse.code).limit(250))]
    return {"products": products, "warehouses": warehouses}


def save_product(db, actor, data):
    from .fx import FX_ACCOUNTS

    ledger.require(actor, "preparer")
    revision = ledger.lock_workspace(db, actor.tenant)
    if db.get(Product, (actor.tenant, data.sku)):
        raise ledger.LedgerError("Product SKU already exists", 409)
    if (not control_code(data.control) or len({data.control, data.cogs, data.variance}) != 3
            or {data.cogs, data.variance} & FX_ACCOUNTS.keys()):
        raise ledger.LedgerError("Use an unused inventory control code from 1300 to 1499 and distinct expense codes")
    if db.get(Account, (actor.tenant, data.control)):
        raise ledger.LedgerError("Select an unused chart code for the inventory control account", 409)
    for code, name in ((data.cogs, "Cost of goods sold"), (data.variance, "Inventory differences")):
        existing = db.get(Account, (actor.tenant, code))
        if existing and existing.kind != "expense":
            raise ledger.LedgerError("Select expense accounts for cost of goods sold and stock differences")
        if existing is None:
            db.add(Account(tenant=actor.tenant, code=code, name=name, kind="expense"))
    db.add(Account(tenant=actor.tenant, code=data.control, name=f"Inventory · {data.name}"[:120], kind="asset"))
    db.flush()
    definition = data.model_dump(mode="json")
    db.add(Product(tenant=actor.tenant, sku=data.sku, control=data.control, definition=definition))
    ledger.audit(db, actor, revision, "inventory_product_created", data.sku)
    return definition


def save_warehouse(db, actor, data):
    ledger.require(actor, "preparer")
    revision = ledger.lock_workspace(db, actor.tenant)
    if db.get(Warehouse, (actor.tenant, data.code)):
        raise ledger.LedgerError("Warehouse code already exists", 409)
    db.add(Warehouse(tenant=actor.tenant, code=data.code, name=data.name))
    ledger.audit(db, actor, revision, "inventory_warehouse_created", data.code)
    return data.model_dump(mode="json")


def product(db, tenant, sku):
    row = db.get(Product, (tenant, sku))
    if not row:
        raise ledger.LedgerError("Inventory product not found", 404)
    return row


def warehouse(db, tenant, code):
    if db.get(Warehouse, (tenant, code)) is None:
        raise ledger.LedgerError("Inventory warehouse not found", 404)


def entries(db, item, through=date.max):
    rows = list(db.scalars(select(StockEntry).where(
        StockEntry.tenant == item.tenant, StockEntry.sku == item.sku, StockEntry.booked <= through
    ).order_by(StockEntry.revision).limit(10001)))
    if len(rows) > 10000:
        raise ledger.LedgerError("This stock history exceeds 10,000 recorded movements", 422)
    return rows


def totals(records):
    by_warehouse = defaultdict(int)
    count, value = 0, 0
    for row in records:
        by_warehouse[row.warehouse] += row.quantity_delta
        count += row.quantity_delta
        value += row.value_delta
        if row.destination:
            by_warehouse[row.destination] -= row.quantity_delta
            count -= row.quantity_delta
    return count, value, by_warehouse


def return_amount(records, data):
    source_id = str(data.source_journal)
    original = next((entry for entry in records if entry.journal_id == source_id), None)
    expected = "purchase" if data.action == "purchase_return" else "issue"
    if (original is None or original.action != expected or original.warehouse != data.warehouse
            or any(row.reversal_of == source_id for row in records)):
        raise ledger.LedgerError("Select a live matching purchase or issue journal from this warehouse", 404)
    returned = abs(sum(row.quantity_delta for row in records if row.source_journal == source_id))
    original_qty = abs(original.quantity_delta)
    if returned + data.quantity_units > original_qty:
        raise ledger.LedgerError("Return exceeds the remaining units on the source movement", 409)
    cost = abs(original.value_delta)
    return (round(Fraction(cost * (returned + data.quantity_units), original_qty))
            - round(Fraction(cost * returned, original_qty)))


def calculate(db, item, data):
    warehouse(db, item.tenant, data.warehouse)
    records = entries(db, item)
    count, value, locations = totals(records)
    if any(row.reference == data.reference.casefold() for row in records):
        raise ledger.LedgerError("Movement reference already exists", 409)
    if records and data.booked < records[-1].booked:
        raise ledger.LedgerError("Backdated stock changes require a reviewed chronological correction", 409)
    if data.action == "opening" and records:
        raise ledger.LedgerError("Opening stock must be the first product movement", 409)
    qty = data.quantity_units
    incoming = data.action in ("opening", "purchase", "sales_return", "adjust_in")
    if not incoming and qty > locations[data.warehouse]:
        raise ledger.LedgerError("Insufficient quantity in this warehouse", 409)
    if data.offset_account:
        account = db.get(Account, (item.tenant, data.offset_account))
        types = ("equity",) if data.action == "opening" else ("asset", "liability")
        if (account is None or account.kind not in types or data.offset_account in {"1100", "1200", "2000", "2100"}
                or control_code(data.offset_account)):
            raise ledger.LedgerError("Select an eligible stock funding or refund account")
    offset = None
    if data.action == "sales_return":
        value_change = return_amount(records, data)
    elif incoming:
        value_change = data.amount_minor
    else:
        value_change = -round(Fraction(value * qty, count))
        if data.action == "purchase_return":
            offset = return_amount(records, data)
            if not offset:
                raise ledger.LedgerError("The source return rounds to zero paise", 409)
    if not value_change:
        raise ledger.LedgerError("Movement rounds to zero paise at the specified quantity", 409)
    if value_change > LIMIT:
        raise ledger.LedgerError("Inventory movement exceeds the transaction limit")
    offset = abs(value_change) if offset is None else offset
    other = data.offset_account or item.definition["cogs" if data.action in ("issue", "sales_return") else "variance"]

    def line(code, amount):
        return JournalLine(account=code, debit=max(amount, 0), credit=max(-amount, 0))

    lines = [line(item.control, value_change), line(other, -offset if incoming else offset)]
    imbalance = sum(entry.debit - entry.credit for entry in lines)
    if imbalance:
        lines.append(line(item.definition["variance"], -imbalance))
    if sum(entry.debit for entry in lines) > LIMIT:
        raise ledger.LedgerError("Inventory journal exceeds the transaction limit")
    evidence_digest = ledger.digest(data.model_dump(mode="json"))
    proposal = Proposal(booked=data.booked, memo=f"Inventory {data.action} · {item.sku} · {evidence_digest}", lines=lines)
    return proposal, (qty if incoming else -qty), value_change, offset


def prepare(db, actor, sku, data):
    ledger.require(actor, "preparer")
    ledger.lock_workspace(db, actor.tenant)
    item = product(db, actor.tenant, sku)
    if db.scalar(select(DraftLink.run_id).join(Run, and_(Run.tenant == DraftLink.tenant, Run.id == DraftLink.run_id))
                 .where(DraftLink.tenant == actor.tenant, DraftLink.sku == sku, Run.status.in_(DRAFTS)).limit(1)):
        raise ledger.LedgerError("Review or cancel the pending movement first", 409)
    proposal, quantity, amount, offset = calculate(db, item, data)
    run = ledger.prepare(db, actor, f"inventory:{sku}:{data.reference.casefold()}", proposal, {
        "kind": "inventory", "sku": sku, "movement": data.model_dump(mode="json"),
        "stock": {"quantity_delta": quantity, "value_delta": amount, "offset_minor": offset},
    })
    db.flush()
    db.add(DraftLink(tenant=actor.tenant, sku=sku, run_id=run.id))
    return run


def by_journal(db, tenant, journal_id):
    return db.scalar(select(StockEntry).where(StockEntry.tenant == tenant, StockEntry.journal_id == journal_id))


def validate_posting(db, run, proposal):
    if run.evidence.get("kind") == "inventory":
        link = db.get(DraftLink, (run.tenant, run.id))
        if link is None or link.sku != run.evidence["sku"]:
            raise ledger.LedgerError("Missing inventory proposal link", 409)
        item = product(db, run.tenant, link.sku)
        movement = Movement.model_validate(run.evidence["movement"])
        expected, quantity, value, offset = calculate(db, item, movement)
        if proposal != expected or run.evidence["stock"] != {
            "quantity_delta": quantity, "value_delta": value, "offset_minor": offset,
        }:
            raise ledger.LedgerError("Inventory state changed after the movement was prepared", 409)
    elif run.reversal_of:
        original = by_journal(db, run.tenant, run.reversal_of)
        if original is None:
            return
        records = entries(db, product(db, run.tenant, original.sku))
        undone = {row.reversal_of for row in records if row.reversal_of}
        latest = next((row for row in reversed(records) if not row.reversal_of and row.journal_id not in undone), None)
        if latest is None or latest.journal_id != original.journal_id or proposal.booked < records[-1].booked:
            raise ledger.LedgerError("Reverse later stock movements before reversing this inventory journal", 409)


def record_posting(db, run, journal, revision):
    if run.evidence.get("kind") == "inventory":
        data = Movement.model_validate(run.evidence["movement"])
        db.add(StockEntry(tenant=run.tenant, revision=revision, sku=run.evidence["sku"], warehouse=data.warehouse,
                          booked=journal.booked, reference=data.reference.casefold(), action=data.action,
                          source_journal=str(data.source_journal) if data.source_journal else None,
                          journal_id=journal.id, **run.evidence["stock"]))
    elif run.reversal_of:
        original = by_journal(db, run.tenant, run.reversal_of)
        if original is not None:
            db.add(StockEntry(tenant=run.tenant, revision=revision, sku=original.sku, warehouse=original.warehouse,
                              booked=journal.booked, reference=f"@reversal:{original.journal_id}", action="reversal",
                              source_journal=original.source_journal, journal_id=journal.id, reversal_of=original.journal_id,
                              quantity_delta=-original.quantity_delta, value_delta=-original.value_delta,
                              offset_minor=-original.offset_minor))


def transfer(db, actor, sku, data):
    ledger.require(actor, "preparer")
    revision = ledger.lock_workspace(db, actor.tenant)
    item = product(db, actor.tenant, sku)
    warehouse(db, actor.tenant, data.warehouse)
    warehouse(db, actor.tenant, data.destination)
    ledger.check_period(db, actor.tenant, data.booked)
    records = entries(db, item)
    reference = data.reference.casefold()
    if data.warehouse == data.destination or (records and data.booked < records[-1].booked):
        raise ledger.LedgerError("Use a different warehouse and a chronological transfer date", 409)
    if any(row.reference == reference for row in records):
        raise ledger.LedgerError("Transfer reference already exists", 409)
    if data.quantity_units > totals(records)[2][data.warehouse]:
        raise ledger.LedgerError("Insufficient quantity in this warehouse", 409)
    db.add(StockEntry(tenant=actor.tenant, revision=revision, sku=sku, warehouse=data.warehouse, destination=data.destination,
                      reference=reference, booked=data.booked, action="transfer", quantity_delta=-data.quantity_units,
                      value_delta=0, offset_minor=0))
    ledger.audit(db, actor, revision, "inventory_transferred", sku, reference=reference,
                 source=data.warehouse, destination=data.destination, quantity_units=data.quantity_units)
    return {"sku": sku, **data.model_dump(mode="json")}


def report(db, tenant, through, sku=None):
    selected = [product(db, tenant, sku)] if sku else list(db.scalars(
        select(Product).where(Product.tenant == tenant).order_by(Product.sku).limit(251)))
    if len(selected) > 250:
        raise ledger.LedgerError("Select a product when the valuation report exceeds 250 products", 422)
    actual = {row["code"]: row["balance"] for row in ledger.report(db, tenant, through)["accounts"]}
    items = []
    for item in selected:
        rows = entries(db, item, through)
        quantity, value, by_warehouse = totals(rows)
        items.append({**item.definition, "quantity_units": quantity, "stock_value_minor": value,
                      "ledger_value_minor": actual[item.control], "difference_minor": actual[item.control] - value,
                      "warehouses": dict(sorted(by_warehouse.items())),
                      "movements": [{"action": row.action, "booked": row.booked.isoformat(), "reference": row.reference,
                                     "journal_id": row.journal_id, "source_journal": row.source_journal,
                                     "reversal_of": row.reversal_of, "warehouse": row.warehouse, "destination": row.destination,
                                     "quantity_delta": row.quantity_delta, "value_delta": row.value_delta,
                                     "verification_path": f"/journals/{row.journal_id}/verification" if row.journal_id else None}
                                    for row in rows]})
    return {"format": "fintessera.inventory-valuation/v1", "method": "moving_weighted_average",
            "currency": "INR", "minor_unit_digits": 2, "through": through.isoformat(), "products": items,
            "status": "difference" if any(row["difference_minor"] for row in items) else "matched"}
