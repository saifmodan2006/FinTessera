"""Tenant-scoped operations inbox derived from persisted business state."""

from sqlalchemy import select

from .documents import bank_rows
from .intake import DocumentReview
from .models import Run


def inbox(db, tenant):
    items = []
    for row in bank_rows(db, tenant):
        if row["status"] != "Matched":
            items.append({"kind": "bank", "reference": row["reference"],
                          "title": row["memo"] or row["reference"], "state": row["status"],
                          "action": "Review bank transaction"})
    reviews = db.scalars(select(DocumentReview).where(DocumentReview.tenant == tenant,
        DocumentReview.prepared_run.is_(None)).order_by(DocumentReview.created.desc()).limit(50))
    for document in reviews:
        items.append({"kind": "document", "reference": document.id,
                      "title": document.extraction["fields"]["number"]["value"] or "Invoice extraction",
                      "state": "Needs review", "action": "Confirm extracted invoice fields"})
    pending = db.scalars(select(Run).where(Run.tenant == tenant, Run.status.in_(("pending", "approved")))
                         .order_by(Run.created.desc()).limit(50))
    for run in pending:
        items.append({"kind": "approval", "reference": run.id, "title": run.proposal["memo"],
                      "state": run.status, "action": "Open the approval queue"})
    return items
