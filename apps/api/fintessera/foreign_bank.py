"""Evidence-backed currency conversion and exclusive foreign bank reconciliation."""

from datetime import date
from typing import Annotated, Literal

from pydantic import Field
from sqlalchemy import ForeignKeyConstraint, JSON, String, and_, select
from sqlalchemy.orm import Mapped, mapped_column

from . import fx, ledger
from .models import Account, BankRow, Base, Journal, Run
from .schemas import Input, Proposal, Reference


class Detail(Base):
    __tablename__ = "foreign_bank_details"
    tenant: Mapped[str] = mapped_column(String(40), primary_key=True)
    reference: Mapped[str] = mapped_column(String(80), primary_key=True)
    details: Mapped[dict] = mapped_column(JSON)
    __table_args__ = (ForeignKeyConstraint(["tenant", "reference"], ["bank_rows.tenant", "bank_rows.reference"]),)


class ImportedRow(fx.Quote):
    reference: Reference
    direction: Literal["credit", "debit"]
    memo: Annotated[str, Field(max_length=160)] = ""


class Statement(Input):
    rows: Annotated[list[ImportedRow], Field(min_length=1, max_length=200)]


class Leg(fx.Quote):
    reference: Reference
    action: Literal["fee", "supplier_refund", "customer_refund"]
    counterpart: Annotated[str, Field(pattern=r"^[0-9]{4}$")]


def import_statement(db, actor, data):
    ledger.require(actor, "preparer")
    revision = ledger.lock_workspace(db, actor.tenant)
    statement_hash = ledger.digest(data.model_dump(mode="json"))
    inserted = duplicates = 0
    seen = set()
    for row in data.rows:
        reference = row.reference.casefold()
        if reference in seen:
            raise ledger.LedgerError("Each statement reference must be unique")
        seen.add(reference)
        quote = fx.convert(db, actor.tenant, row)
        sign = 1 if row.direction == "credit" else -1
        evidence = {**quote, "original_minor": sign * quote["original_minor"], "base_minor": sign * quote["base_minor"]}
        previous = db.get(BankRow, (actor.tenant, reference))
        if previous:
            detail = db.get(Detail, (actor.tenant, reference))
            if (not detail or detail.details != evidence
                    or (previous.booked, previous.amount, previous.memo) != (row.booked, evidence["base_minor"], row.memo)):
                raise ledger.LedgerError("An existing bank reference has different statement evidence", 409)
            duplicates += 1
            continue
        ledger.check_period(db, actor.tenant, row.booked)
        db.add(BankRow(tenant=actor.tenant, reference=reference, booked=row.booked, amount=evidence["base_minor"],
                       memo=row.memo, provenance=statement_hash))
        db.flush()
        db.add(Detail(tenant=actor.tenant, reference=reference, details=evidence))
        inserted += 1
    ledger.audit(db, actor, revision, "foreign_bank_imported", statement_hash, inserted=inserted, duplicates=duplicates)
    return {"inserted": inserted, "duplicates": duplicates, "sha256": statement_hash}


def leg_proposal(db, tenant, data):
    account = db.get(Account, (tenant, data.counterpart))
    kind = "revenue" if data.action == "customer_refund" else "expense"
    if account is None or account.kind != kind or data.counterpart in fx.FX_ACCOUNTS:
        raise ledger.LedgerError("Select a company operating expense or sales account for this bank leg")
    quote = fx.convert(db, tenant, data)
    cash = quote["base_minor"]
    pair = ("1000", data.counterpart) if data.action == "supplier_refund" else (data.counterpart, "1000")
    request = data.model_dump(mode="json")
    proposal = Proposal(booked=data.booked, memo=f"Foreign bank {data.action} · {ledger.digest(request)}",
                        lines=[{"account": pair[0], "debit": cash}, {"account": pair[1], "credit": cash}])
    return proposal, {"kind": "fx_bank_leg", "quote": quote, "request": request}


def prepare_leg(db, actor, data):
    ledger.require(actor, "preparer")
    ledger.lock_workspace(db, actor.tenant)
    proposal, evidence = leg_proposal(db, actor.tenant, data)
    return ledger.prepare(db, actor, f"fx-bank:{data.reference.casefold()}", proposal, evidence)


def validate_posting(db, run, proposal):
    if run.evidence.get("kind") == "fx_bank_leg":
        expected, evidence = leg_proposal(db, run.tenant, Leg.model_validate(run.evidence["request"]))
        if proposal != expected or run.evidence != evidence:
            raise ledger.LedgerError("Foreign bank journal evidence changed after preparation", 409)


def journal_quote(evidence, base_minor):
    if evidence.get("kind") == "fx_payment":
        quote = evidence["settlement"]
    elif evidence.get("kind") == "fx_bank_leg":
        quote = evidence["quote"]
    else:
        return None
    if quote["base_minor"] != abs(base_minor):
        return None
    return {**quote, "original_minor": quote["original_minor"] if base_minor > 0 else -quote["original_minor"],
            "base_minor": base_minor, "realized_gain_loss_minor": evidence.get("realized_gain_loss_minor", 0)}


def group_evidence(db, tenant, rows, journals):
    signed_banks = []
    for row in sorted(rows, key=lambda item: item.reference):
        detail = db.get(Detail, (tenant, row.reference))
        if detail is None or detail.details["base_minor"] != row.amount:
            raise ledger.LedgerError("Every foreign bank row requires matching rate evidence", 409)
        signed_banks.append({"reference": row.reference, "statement_sha256": row.provenance, **detail.details})
    signed_journals = []
    for identifier, _, amount in sorted(journals):
        run_id = db.get(Journal, (tenant, identifier)).run_id
        quote = journal_quote(db.get(Run, (tenant, run_id)).evidence, int(amount))
        if quote is None:
            raise ledger.LedgerError("Every selected journal needs a verified original-currency cash amount", 409)
        signed_journals.append({"journal_id": identifier, "verification_path": f"/journals/{identifier}/verification", **quote})
    currencies = {row["rate"]["currency"] for row in signed_banks + signed_journals}
    if len(currencies) != 1:
        raise ledger.LedgerError("Reconcile one original currency at a time", 409)
    bank = sum(row["original_minor"] for row in signed_banks)
    posted = sum(row["original_minor"] for row in signed_journals)
    base = sum(row["base_minor"] for row in signed_banks) - sum(row["base_minor"] for row in signed_journals)
    unit = next(iter(currencies))
    return {"currency": unit, "minor_unit_digits": fx.PRECISION[unit], "bank_original_minor": bank,
            "journal_original_minor": posted, "residual_original_minor": bank - posted,
            "residual_inr_minor": base, "bank_rows": signed_banks, "cash_journals": signed_journals,
            "confirmable": bool(bank) and bank == posted and base == 0}


def review(db, tenant, since, through):
    from .bank_reconciliation import BankClaim, available_cash

    if since > through:
        raise ledger.LedgerError("Select an end date on or after the start date")
    rows = db.execute(select(BankRow, Detail, BankClaim.batch_id)
        .join(Detail, and_(Detail.tenant == BankRow.tenant, Detail.reference == BankRow.reference))
        .outerjoin(BankClaim, and_(BankClaim.tenant == BankRow.tenant, BankClaim.reference == BankRow.reference))
        .where(BankRow.tenant == tenant, BankRow.booked.between(since, through))
        .order_by(BankRow.booked, BankRow.reference).limit(101)).all()
    cash = available_cash(tenant)
    journals = db.execute(select(cash.c.id, cash.c.booked, cash.c.amount, Run.evidence)
        .join(Journal, and_(Journal.tenant == tenant, Journal.id == cash.c.id))
        .join(Run, and_(Run.tenant == Journal.tenant, Run.id == Journal.run_id))
        .where(cash.c.booked.between(since, through), Run.evidence["kind"].as_string().in_(("fx_payment", "fx_bank_leg")))
        .order_by(cash.c.booked, cash.c.id).limit(101)).all()
    return {"base_currency": "INR", "minor_unit_digits": 2, "from": since.isoformat(), "through": through.isoformat(),
            "bank_rows": [{"reference": row.reference, "booked": row.booked.isoformat(), "memo": row.memo,
                           "batch_id": claim, "statement_sha256": row.provenance, **detail.details}
                          for row, detail, claim in rows[:100]],
            "available_journals": [{"journal_id": jid, "booked": booked.isoformat(), **quote}
                                   for jid, booked, amount, evidence in journals[:100]
                                   if (quote := journal_quote(evidence, int(amount))) is not None],
            "truncated": len(rows) > 100 or len(journals) > 100}
