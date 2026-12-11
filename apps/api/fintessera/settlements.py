"""Stripe itemized payout evidence for INR bank reconciliation."""

from collections import defaultdict
import csv
from datetime import date
from hashlib import sha256
from io import StringIO
import re
from typing import Annotated
from uuid import UUID

from pydantic import Field
from sqlalchemy import ForeignKeyConstraint, String
from sqlalchemy.orm import Mapped, mapped_column

from . import bank_reconciliation, ledger
from .models import Base
from .schemas import Input, to_minor

ID = re.compile(r"[A-Za-z0-9_]{1,80}")
StripePayoutID = Annotated[str, Field(pattern=r"^po_[A-Za-z0-9_]{1,77}$")]
REQUIRED = frozenset({
    "automatic_payout_id", "balance_transaction_id", "currency", "reporting_category", "gross", "fee", "net",
})
SIGNED_CATEGORIES = {"charge": 1, "refund": -1, "dispute": -1, "dispute_reversal": 1}


class PayoutSource(Base):
    __tablename__ = "stripe_payout_sources"
    tenant: Mapped[str] = mapped_column(String(40), primary_key=True)
    source: Mapped[str] = mapped_column(String(84), primary_key=True)
    batch_id: Mapped[str] = mapped_column(String(36), index=True)
    __table_args__ = (
        ForeignKeyConstraint(["tenant", "batch_id"], ["bank_match_batches.tenant", "bank_match_batches.id"]),
    )


class StripeReport(Input):
    csv_text: Annotated[str, Field(min_length=1, max_length=100_000)]


class JournalEvidence(Input):
    gross: UUID
    fee: UUID | None = None


class StripeMatch(StripeReport):
    selection: bank_reconciliation.MatchSelection
    transactions: Annotated[dict[str, JournalEvidence], Field(min_length=1, max_length=500)]


def minor_or_zero(value):
    if value in {"0", "0.0", "0.00"}:
        return 0
    return to_minor(value)


def parse_stripe(raw):
    reader = csv.DictReader(StringIO(raw.removeprefix("\ufeff"), newline=""), strict=True)
    rows, transaction_ids = [], set()
    payout = None
    try:
        fields = reader.fieldnames or []
        if len(fields) != len(set(fields)) or not REQUIRED.issubset(fields):
            raise ValueError("Use Stripe itemized payout reconciliation CSV with the required columns")
        for row in reader:
            if len(rows) == 500 or None in row or any(value is None for value in row.values()):
                raise ValueError("Use a complete CSV with at most 500 transactions")
            payout_id = row["automatic_payout_id"]
            identifier = row["balance_transaction_id"]
            if not ID.fullmatch(payout_id) or not ID.fullmatch(identifier) or not payout_id.startswith("po_") or not identifier.startswith("txn_"):
                raise ValueError("The Stripe payout or balance transaction identifier is invalid")
            if payout not in (None, payout_id) or row.get("connected_account_id"):
                raise ValueError("Supply one direct Stripe payout per report")
            if identifier in transaction_ids:
                raise ValueError("The same Stripe balance transaction appears twice")
            if row["currency"].casefold() != "inr":
                raise ValueError("Stripe payout review currently supports INR")
            category = row["reporting_category"]
            direction = SIGNED_CATEGORIES.get(category)
            if direction is None:
                raise ValueError("The report contains an unsupported Stripe reporting category")
            gross, fee, net = (minor_or_zero(row[key]) for key in ("gross", "fee", "net"))
            if direction * gross <= 0 or gross - fee != net:
                raise ValueError("Stripe transaction gross, fee and net do not agree")
            if minor_or_zero(row.get("withheld_tax") or "0"):
                raise ValueError("Review withholding separately before reconciling this payout")
            order = row.get("order_id", "")
            if order and not ID.fullmatch(order):
                raise ValueError("The Stripe order identifier is invalid")
            transaction_ids.add(identifier)
            payout = payout_id
            rows.append({"id": identifier, "category": category, "order_id": order or None,
                         "gross_minor": gross, "fee_minor": fee, "net_minor": net})
    except (csv.Error, ValueError) as error:
        raise ledger.LedgerError(str(error), 422) from error
    if not rows:
        raise ledger.LedgerError("No Stripe balance transactions were supplied", 422)
    rows.sort(key=lambda row: row["id"])
    return {"provider": "stripe", "payout_id": payout, "currency": "INR", "precision": 2,
            "sha256": sha256(raw.encode("utf-8")).hexdigest(), "transactions": rows,
            "expected_payout_minor": sum(row["net_minor"] for row in rows),
            "missing_order_ids": [row["id"] for row in rows if not row["order_id"]]}


def review(db, tenant, report):
    evidence = parse_stripe(report.csv_text)
    batch = payout_batch(db, tenant, evidence["payout_id"])
    evidence["status"] = "pending"
    if batch["status"] != "unrecorded":
        same_report = batch["evidence"]["settlement"]["sha256"] == evidence["sha256"]
        evidence.update(status=batch["status"] if same_report else "conflicting_report", batch_id=batch["id"])
    return evidence


def payout_batch(db, tenant, payout_id):
    claim = db.get(PayoutSource, (tenant, "po:" + payout_id))
    if claim is None:
        return {"payout_id": payout_id, "status": "unrecorded"}
    return bank_reconciliation.read_batch(db, tenant, claim.batch_id)


def reconcile(db, actor, report):
    ledger.require(actor, "approver")
    evidence = parse_stripe(report.csv_text)
    rows = evidence["transactions"]
    if {row["id"] for row in rows} != report.transactions.keys():
        raise ledger.LedgerError("Supply exact journal evidence for every Stripe balance transaction", 422)
    expected = defaultdict(int)
    directions = {}
    for row in rows:
        links = report.transactions[row["id"]]
        if bool(links.fee) != bool(row["fee_minor"]) or links.fee == links.gross:
            raise ledger.LedgerError("Supply a separate approved cash journal for each nonzero fee", 422)
        expected[str(links.gross)] += row["gross_minor"]
        row["gross_journal_id"] = str(links.gross)
        if links.fee:
            expected[str(links.fee)] -= row["fee_minor"]
            row["fee_journal_id"] = str(links.fee)
        for journal, amount in ((links.gross, row["gross_minor"]), (links.fee, -row["fee_minor"])):
            if journal is not None and directions.setdefault(journal, amount > 0) != (amount > 0):
                raise ledger.LedgerError("Use separate cash journals for receipts and deductions", 422)

    def attach(batch, bank):
        actual = {row["journal_id"]: row["amount_minor"] for row in bank["cash_journals"]}
        if actual != expected or bank["bank_net_minor"] != evidence["expected_payout_minor"]:
            raise ledger.LedgerError("Stripe, bank and assigned journal evidence must agree", 409)
        for row in bank["bank_rows"]:
            ledger.check_period(db, actor.tenant, date.fromisoformat(row["booked"]))
        journal_digests = {}
        for identifier in actual:
            verified = ledger.verification(db, actor.tenant, identifier)
            if verified["status"] != "verified" or not verified["approved_by"] or verified["prepared_by"] == verified["approved_by"]:
                raise ledger.LedgerError("Stripe reconciliation requires independently approved and verified journals", 409)
            journal_digests[identifier] = verified["observed_digest"]
        keys = ["po:" + evidence["payout_id"], *("tx:" + row["id"] for row in rows)]
        previous = db.get(PayoutSource, (actor.tenant, keys[0]))
        if previous is not None:
            prior_batch = bank_reconciliation.read_batch(db, actor.tenant, previous.batch_id)
            if prior_batch["status"] != "released" or prior_batch["evidence"]["settlement"]["sha256"] != evidence["sha256"]:
                raise ledger.LedgerError("A Stripe payout or balance transaction was already reconciled", 409)
        for key in keys:
            claim = db.get(PayoutSource, (actor.tenant, key))
            if claim is None:
                db.add(PayoutSource(tenant=actor.tenant, source=key, batch_id=batch.id))
            elif previous is None or claim.batch_id != prior_batch["id"]:
                raise ledger.LedgerError("A Stripe payout or balance transaction was already reconciled", 409)
            else:
                claim.batch_id = batch.id
        return {"settlement": {**evidence, "journal_digests": journal_digests}}

    return bank_reconciliation.confirm(db, actor, report.selection, attach_evidence=attach)
