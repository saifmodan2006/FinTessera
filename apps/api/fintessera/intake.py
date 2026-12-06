"""Invoice intake, evidence collection and reviewed draft preparation."""

from datetime import date, datetime
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import subprocess
import sys
from threading import BoundedSemaphore
from time import time
from uuid import uuid4

import httpx
from sqlalchemy import BigInteger, ForeignKey, ForeignKeyConstraint, JSON, String, UniqueConstraint, select
from sqlalchemy.orm import Mapped, mapped_column

from .ledger import LedgerError, audit, lock_workspace, require
from .models import Base, Run
from .schemas import Invoice, to_minor

MAX_UPLOAD = 2 * 1024 * 1024
CAPACITY = BoundedSemaphore(2)
MEDIA = {"application/pdf", "image/jpeg", "image/png"}
FIELDS = {
    "number": r"invoice (?:number|no\.?|#)|bill (?:number|no\.?)",
    "booked": r"invoice date|bill date|date issued",
    "supplier": r"supplier(?: name)?|seller(?: name)?|vendor(?: name)?|from",
    "customer": r"customer(?: name)?|buyer(?: name)?|bill to",
    "supplier_gstin": r"supplier gstin|seller gstin|vendor gstin",
    "customer_gstin": r"customer gstin|buyer gstin|recipient gstin",
    "currency": r"currency",
    "subtotal": r"subtotal|sub total|taxable (?:amount|value)",
    "tax": r"total (?:tax|gst)|tax total",
    "total": r"grand total|invoice total|total payable|total amount due|amount due",
}


class DocumentReview(Base):
    __tablename__ = "document_reviews"
    tenant: Mapped[str] = mapped_column(ForeignKey("workspaces.id"), primary_key=True)
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    sha256: Mapped[str] = mapped_column(String(64))
    media: Mapped[str] = mapped_column(String(32))
    extraction: Mapped[dict] = mapped_column(JSON)
    created: Mapped[int] = mapped_column(BigInteger)
    prepared_run: Mapped[str | None] = mapped_column(String(36))
    __table_args__ = (
        UniqueConstraint("tenant", "sha256"),
        ForeignKeyConstraint(["tenant", "prepared_run"], ["runs.tenant", "runs.id"]),
    )


def extract_local(raw, media):
    if media not in MEDIA:
        raise LedgerError("Use a PDF, PNG, or JPEG document", 415)
    return run_worker(raw, media)["pages"]


def run_worker(raw, media, *, local=False):
    if not local:
        socket = os.environ.get("FINTESSERA_PARSER_SOCKET")
        if socket:
            return from_socket(socket, raw, media)
        if os.environ.get("FINTESSERA_REQUIRE_ISOLATED_PARSER") == "1":
            raise LedgerError("The isolated document parser is unavailable", 503)
    if not CAPACITY.acquire(blocking=False):
        raise LedgerError("Document extraction is busy. Retry shortly.", 429)
    child_env = {key: os.environ[key] for key in ("PATH", "SystemRoot", "TEMP", "TMP", "TMPDIR")
                 if key in os.environ}
    child_env["OMP_THREAD_LIMIT"] = "1"
    try:
        worker = Path(__file__).with_name("extract_worker.py")
        outcome = subprocess.run([sys.executable, str(worker), media], input=raw, capture_output=True,
                                 timeout=18, check=True, env=child_env)
        data = json.loads(outcome.stdout)
    except (OSError, subprocess.SubprocessError, ValueError):
        raise LedgerError("Document extraction stopped within its resource limits") from None
    finally:
        CAPACITY.release()
    if "unavailable" in data:
        raise LedgerError(data["unavailable"], 503)
    if "error" in data:
        raise LedgerError(data["error"])
    return data


def from_socket(socket, raw, media):
    try:
        with httpx.Client(transport=httpx.HTTPTransport(uds=socket), timeout=21,
                          follow_redirects=False, trust_env=False) as client:
            response = client.post("http://parser/extract", content=raw, headers={"Content-Type": media})
        if response.status_code in (413, 415, 422, 429, 503):
            detail = response.json().get("detail", "Document extraction failed")
            raise LedgerError(detail, response.status_code)
        response.raise_for_status()
        return response.json()
    except (httpx.HTTPError, ValueError) as exc:
        if isinstance(exc, LedgerError):
            raise
        raise LedgerError("The isolated document parser is unavailable", 503) from None


def normalize(field, raw):
    if field == "booked":
        for pattern, fmt in ((r"\d{4}-\d{2}-\d{2}", "%Y-%m-%d"),
                             (r"\d{1,2}/\d{1,2}/\d{4}", "%d/%m/%Y")):
            if re.fullmatch(pattern, raw):
                return datetime.strptime(raw, fmt).date().isoformat()
        return None
    if field in ("total", "subtotal", "tax"):
        raw = re.sub(r"^(?:INR\s*|₹\s*)", "", raw, flags=re.I)
        if not re.fullmatch(r"(?:\d{1,11}|\d{1,3}(?:,\d{3})+|\d{1,2}(?:,\d{2})*,\d{3})(?:\.\d{1,2})?", raw):
            return None
        value = raw.replace(",", "")
        if field != "total" and value in ("0", "0.0", "0.00"):
            return "0.00"
        amount = to_minor(value)
        return f"{amount // 100}.{amount % 100:02d}"
    if field == "currency":
        return raw.upper() if re.fullmatch(r"[A-Za-z]{3}", raw) else None
    if field.endswith("gstin"):
        value = raw.upper()
        return value if re.fullmatch(r"[0-9]{2}[A-Z]{5}[0-9]{4}[A-Z][A-Z0-9]{3}", value) else None
    return raw if len(raw) <= 80 else None


def collect(pages):
    observed = {field: [] for field in FIELDS}
    expressions = [(field, re.compile(rf"^(?:{label})\s*(?::|-)\s*(.+)$", re.I))
                   for field, label in FIELDS.items()]
    for page in pages:
        for index, line in enumerate(page["lines"], 1):
            for field, expression in expressions:
                match = expression.fullmatch(line)
                if field == "total" and re.search(r"\bINR\b|₹", line, re.I) and match:
                    observed["currency"].append({"page": page["page"], "line": index, "method": page["method"],
                                                 "value": "INR", "text": line})
                if match:
                    try:
                        value = normalize(field, match[1])
                    except ValueError:
                        value = None
                    if len(observed[field]) < 6:
                        observed[field].append({"page": page["page"], "line": index, "method": page["method"],
                                                "value": value, "text": line})
    fields = {}
    for field, candidates in observed.items():
        options = {row["value"] for row in candidates}
        value = next(iter(options)) if len(options) == 1 else None
        suspect = len(candidates) >= 6
        if suspect:
            value = None
        if value is None:
            confidence = "needs_review" if candidates else "missing"
        else:
            confidence = "ocr_review" if any(row["method"] == "ocr" for row in candidates) else "label_match"
        fields[field] = {"value": value, "confidence": confidence, "sources": candidates[:6]}
    notes = []
    if any(not page["lines"] for page in pages):
        notes.append("One or more pages did not yield text. Review the original before preparing a draft.")
    amounts = [fields[field]["value"] for field in ("subtotal", "tax", "total")]
    if all(amounts):
        minor = [int(value.replace(".", "")) for value in amounts]
        if minor[0] + minor[1] != minor[2]:
            notes.append("Extracted subtotal and tax do not add up to the invoice total.")
    return fields, notes


def review_info(review):
    return {"id": review.id, "sha256": review.sha256, "media": review.media,
            "created": review.created, "run_id": review.prepared_run, **review.extraction}


def receive(db, actor, raw, media):
    require(actor, "preparer")
    if len(raw) > MAX_UPLOAD:
        raise LedgerError("Document exceeds 2 MiB", 413)
    sha = sha256(raw).hexdigest()
    existing = select(DocumentReview).where(DocumentReview.tenant == actor.tenant,
                                            DocumentReview.sha256 == sha)
    previous = db.scalar(existing)
    if previous:
        return review_info(previous)
    # PDF parsing and OCR complete before acquiring the tenant write lock.
    pages = extract_local(raw, media)
    fields, notes = collect(pages)
    revision = lock_workspace(db, actor.tenant)
    previous = db.scalar(existing)
    if previous:
        return review_info(previous)
    review = DocumentReview(tenant=actor.tenant, id=str(uuid4()), sha256=sha, media=media,
                            extraction={"fields": fields, "notes": notes,
                                        "pages": [{"page": page["page"], "method": page["method"]}
                                                  for page in pages]},
                            created=int(time()))
    db.add(review)
    audit(db, actor, revision, "document_extracted", review.id, sha256=sha)
    return review_info(review)


def get_review(db, tenant, review_id):
    review = db.get(DocumentReview, (tenant, review_id))
    if review is None:
        raise LedgerError("Document review not found", 404)
    return review


def to_draft(db, actor, review_id, invoice: Invoice):
    from .documents import prepare_invoice

    require(actor, "preparer")
    lock_workspace(db, actor.tenant)
    review = get_review(db, actor.tenant, review_id)
    reviewed = invoice.model_dump(mode="json", exclude_none=True)
    if review.prepared_run is not None:
        prior = db.get(Run, (actor.tenant, review.prepared_run))
        if prior.evidence["fields"] != reviewed:
            raise LedgerError("A draft already exists for different reviewed values", 409)
        return prior
    party_key = "supplier" if invoice.direction == "purchase" else "customer"
    extracted = review.extraction["fields"]
    corrected = [key for key in ("number", "booked", "currency", "total")
                 if extracted[key]["value"] != reviewed[key]]
    if extracted[party_key]["value"] != reviewed["party"]:
        corrected.append("party")
    if invoice.due is not None:
        corrected.append("due")
    run = prepare_invoice(db, actor, invoice, review.sha256,
                          {"review_id": review.id, "observations": review.extraction,
                           "corrected_fields": corrected})
    db.flush()
    review.prepared_run = run.id
    return run
