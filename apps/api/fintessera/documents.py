import csv
from datetime import date
from hashlib import sha256
from io import StringIO
import json

from pydantic import ValidationError
from sqlalchemy import select

from .ledger import LedgerError, audit, digest, lock_workspace, prepare, require
from .models import BankRow
from .bank_feed import linked_journals, proposals, unused_cash
from .schemas import Invoice, Reference, to_minor
from pydantic import TypeAdapter

MAX_DOCUMENT = 128 * 1024
REFERENCE = TypeAdapter(Reference)
COLUMNS = {"reference", "booked", "amount", "memo"}


def unique_fields(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("Duplicate document field")
        result[key] = value
    return result

def invoice_draft(db, actor, raw, media):
    require(actor, "preparer")
    if len(raw) > MAX_DOCUMENT:
        raise LedgerError("Document exceeds 128 KiB", 413)
    try:
        if media == "application/pdf" and raw.startswith(b"%PDF-"):
            from .intake import run_worker

            metadata = run_worker(raw, "fintessera-invoice-metadata")["metadata"]
            data = json.loads(metadata, object_pairs_hook=unique_fields)
        elif media == "application/json":
            data = json.loads(raw.decode("utf-8-sig"), object_pairs_hook=unique_fields)
        else:
            raise LedgerError("Use JSON or a supported invoice PDF", 415)
        invoice = Invoice.model_validate(data)
        invoice.as_proposal()
    except LedgerError:
        raise
    except (ValidationError, ValueError, RecursionError, KeyError, TypeError):
        raise LedgerError("Document does not match the supported invoice format") from None
    return prepare_invoice(db, actor, invoice, sha256(raw).hexdigest())


def prepare_invoice(db, actor, invoice, source_hash, review=None):
    # Preserve the established business fingerprint for legacy and reviewed imports.
    source = f"invoice:{digest([invoice.direction, invoice.party.casefold(), invoice.number.casefold()])}"
    evidence = {"kind": "invoice", "sha256": source_hash,
                "fields": invoice.model_dump(mode="json", exclude_none=True), "tax_review": "not evaluated"}
    if review is not None:
        evidence.update(review)
    return prepare(db, actor, source, invoice.as_proposal(), evidence)


def invoice_workbook(db, actor, raw):
    from .intake import run_worker
    from .spreadsheet import INVOICE_WORKBOOK

    require(actor, "preparer")
    parsed = run_worker(raw, INVOICE_WORKBOOK)["accounting_rows"]
    drafts = []
    seen = set()
    for entry in parsed:
        try:
            invoice = Invoice.model_validate(entry["fields"])
            invoice.as_proposal()
        except (ValidationError, ValueError):
            raise LedgerError(f"Invalid invoice in workbook row {entry['row']}") from None
        identity = (invoice.direction, invoice.party.casefold(), invoice.number.casefold())
        if identity in seen:
            raise LedgerError(f"Duplicate invoice in workbook row {entry['row']}", 409)
        seen.add(identity)
        drafts.append((invoice, entry["row"]))
    source_hash = sha256(raw).hexdigest()
    return [prepare_invoice(db, actor, invoice, source_hash, {"workbook_row": row}) for invoice, row in drafts]


def import_csv(db, actor, raw):
    require(actor, "preparer")
    if len(raw) > MAX_DOCUMENT:
        raise LedgerError("Bank statement exceeds 128 KiB", 413)
    try:
        reader = csv.DictReader(StringIO(raw.decode("utf-8-sig"), newline=""), strict=True)
        if not reader.fieldnames or len(reader.fieldnames) != len(COLUMNS) or set(reader.fieldnames) != COLUMNS:
            raise ValueError
        rows = []
        for row in reader:
            if len(rows) >= 500 or None in row or None in row.values() or len(row["memo"]) > 160:
                raise ValueError
            booked = date.fromisoformat(row["booked"])
            if booked.isoformat() != row["booked"]:
                raise ValueError
            rows.append((REFERENCE.validate_python(row["reference"]).casefold(), booked,
                         to_minor(row["amount"]), row["memo"]))
        if not rows:
            raise ValueError
    except (ValueError, KeyError, csv.Error):
        raise LedgerError("Use CSV columns reference, booked, amount and memo with ISO dates") from None
    return persist_bank_rows(db, actor, raw, rows, lock_workspace(db, actor.tenant))


def import_xlsx(db, actor, raw, media):
    from .intake import run_worker

    require(actor, "preparer")
    parsed = run_worker(raw, media)["bank_rows"]
    rows = []
    try:
        for reference, booked, amount, memo in parsed:
            day = date.fromisoformat(booked)
            if day.isoformat() != booked or len(memo) > 160:
                raise ValueError
            rows.append((REFERENCE.validate_python(reference).casefold(), day, to_minor(amount), memo))
    except (TypeError, ValueError):
        raise LedgerError("The workbook contains invalid bank records") from None
    return persist_bank_rows(db, actor, raw, rows, lock_workspace(db, actor.tenant))


def persist_bank_rows(db, actor, raw, rows, revision):
    from .foreign_bank import Detail

    file_hash = sha256(raw).hexdigest()
    inserted, duplicates = 0, 0
    for reference, booked, amount, memo in rows:
        previous = db.get(BankRow, (actor.tenant, reference))
        if previous is not None:
            if (db.get(Detail, (actor.tenant, reference)) is not None
                    or (previous.booked, previous.amount, previous.memo) != (booked, amount, memo)):
                raise LedgerError("An existing bank reference has different details", 409)
            duplicates += 1
            continue
        db.add(BankRow(tenant=actor.tenant, reference=reference, booked=booked, amount=amount,
                       memo=memo, provenance=file_hash))
        inserted += 1
    audit(db, actor, revision, "bank_imported", file_hash, inserted=inserted, duplicates=duplicates)
    return {"inserted": inserted, "duplicates": duplicates, "sha256": file_hash}


def candidates(db, row):
    results = unused_cash(db, row, True)
    return [{"journal_id": jid, "booked": booked.isoformat(), "amount": int(amount),
             "reason": "Same signed cash amount within three calendar days"} for jid, booked, amount in results]


def bank_rows(db, tenant):
    from .bank_reconciliation import BankClaim

    rows = db.scalars(select(BankRow).where(BankRow.tenant == tenant)
                      .order_by(BankRow.booked.desc(), BankRow.reference).limit(100)).all()
    batches = dict(db.execute(select(BankClaim.reference, BankClaim.batch_id).where(
        BankClaim.tenant == tenant, BankClaim.reference.in_([row.reference for row in rows]))).all())
    results = []
    for row in rows:
        links = linked_journals(db, tenant, row.reference)
        matched = bool(row.matched_journal or links)
        suggestions = [] if matched else candidates(db, row)
        groups = [] if matched else proposals(db, row)
        status = "Matched" if matched else ("Review" if suggestions or groups else "Unmatched")
        results.append({"reference": row.reference, "booked": row.booked.isoformat(), "amount": row.amount,
                        "memo": row.memo, "status": status, "suggestions": suggestions,
                        "journal_id": row.matched_journal, "group_journal_ids": links, "groups": groups,
                        "batch_id": batches.get(row.reference)})
    return results


def match(db, actor, reference, journal_id):
    require(actor, "approver")
    revision = lock_workspace(db, actor.tenant)
    row = db.get(BankRow, (actor.tenant, reference.casefold()))
    if row is None:
        raise LedgerError("Bank record not found", 404)
    if (row.matched_journal or linked_journals(db, actor.tenant, row.reference)
            or not any(item["journal_id"] == journal_id for item in candidates(db, row))):
        raise LedgerError("This journal is unavailable as an exact payment match", 409)
    row.matched_journal = journal_id
    audit(db, actor, revision, "bank_matched", row.reference, journal_id=journal_id)
    return {"reference": row.reference, "journal_id": journal_id, "status": "Matched"}
