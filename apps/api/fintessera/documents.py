import csv
from datetime import date, timedelta
from hashlib import sha256
from io import BytesIO, StringIO
import json

from pypdf import PdfReader
from pypdf.errors import PdfReadError
from pydantic import ValidationError
from sqlalchemy import and_, func, select

from .ledger import LedgerError, audit, digest, lock_workspace, prepare, require
from .models import BankRow, Journal, Line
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
            reader = PdfReader(BytesIO(raw), strict=True)
            if reader.is_encrypted or len(reader.pages) != 1:
                raise LedgerError("Use a one-page unencrypted text PDF")
            # Only the invoice fields in an explicit metadata envelope are supported.
            text = (reader.metadata or {}).get("/FinTesseraInvoice", "")
            if not isinstance(text, str) or len(text) > 4096:
                raise LedgerError("Invoice metadata must be a bounded JSON object")
            data = json.loads(text, object_pairs_hook=unique_fields)
        elif media == "application/json":
            data = json.loads(raw.decode("utf-8-sig"), object_pairs_hook=unique_fields)
        else:
            raise LedgerError("Use JSON or a supported invoice PDF", 415)
        invoice = Invoice.model_validate(data)
        proposal = invoice.as_proposal()
    except LedgerError:
        raise
    except (ValidationError, ValueError, PdfReadError, RecursionError, KeyError, TypeError):
        raise LedgerError("Document does not match the supported invoice format") from None
    # Hash the normalized identity before storing it. Delimiters in fields cannot collide.
    source = f"invoice:{digest([invoice.direction, invoice.party.casefold(), invoice.number.casefold()])}"
    return prepare(db, actor, source, proposal,
                   {"kind": "invoice", "sha256": sha256(raw).hexdigest(),
                    "fields": invoice.model_dump(mode="json"), "tax_review": "not evaluated"})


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
    revision = lock_workspace(db, actor.tenant)
    file_hash = sha256(raw).hexdigest()
    inserted, duplicates = 0, 0
    for reference, booked, amount, memo in rows:
        previous = db.get(BankRow, (actor.tenant, reference))
        if previous is not None:
            if (previous.booked, previous.amount, previous.memo) != (booked, amount, memo):
                raise LedgerError("An existing bank reference has different details", 409)
            duplicates += 1
            continue
        db.add(BankRow(tenant=actor.tenant, reference=reference, booked=booked, amount=amount,
                       memo=memo, provenance=file_hash))
        inserted += 1
    audit(db, actor, revision, "bank_imported", file_hash, inserted=inserted, duplicates=duplicates)
    return {"inserted": inserted, "duplicates": duplicates, "sha256": file_hash}


def candidates(db, row):
    cash = func.sum(Line.debit - Line.credit)
    used = select(BankRow.matched_journal).where(BankRow.tenant == row.tenant,
                                                 BankRow.matched_journal.is_not(None))
    low = max(date.min.toordinal(), row.booked.toordinal() - 3)
    high = min(date.max.toordinal(), row.booked.toordinal() + 3)
    results = db.execute(
        select(Journal.id, Journal.booked, cash)
        .join(Line, and_(Line.tenant == Journal.tenant, Line.journal_id == Journal.id))
        .where(Journal.tenant == row.tenant, Line.account == "1000", Journal.id.not_in(used),
               Journal.booked.between(date.fromordinal(low), date.fromordinal(high)))
        .group_by(Journal.id, Journal.booked).having(cash == row.amount)
        .order_by(Journal.booked, Journal.id).limit(20))
    return [{"journal_id": jid, "booked": booked, "amount": int(amount),
             "reason": "Same signed cash amount within three calendar days"} for jid, booked, amount in results]


def bank_rows(db, tenant):
    rows = db.scalars(select(BankRow).where(BankRow.tenant == tenant)
                      .order_by(BankRow.booked.desc(), BankRow.reference).limit(100)).all()
    results = []
    for row in rows:
        suggestions = candidates(db, row) if row.matched_journal is None else []
        status = "Matched" if row.matched_journal else ("Review" if suggestions else "Unmatched")
        results.append({"reference": row.reference, "booked": row.booked, "amount": row.amount,
                        "memo": row.memo, "status": status, "suggestions": suggestions,
                        "journal_id": row.matched_journal})
    return results


def match(db, actor, reference, journal_id):
    require(actor, "approver")
    revision = lock_workspace(db, actor.tenant)
    row = db.get(BankRow, (actor.tenant, reference.casefold()))
    if row is None:
        raise LedgerError("Bank record not found", 404)
    if row.matched_journal or not any(item["journal_id"] == journal_id for item in candidates(db, row)):
        raise LedgerError("This journal is unavailable as an exact payment match", 409)
    row.matched_journal = journal_id
    audit(db, actor, revision, "bank_matched", row.reference, journal_id=journal_id)
    return {"reference": row.reference, "journal_id": journal_id, "status": "Matched"}
