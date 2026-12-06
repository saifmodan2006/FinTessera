"""Trace a posted journal to its review, approvals and payment or bank links."""

from sqlalchemy import select

from . import ledger
from .bank_feed import GroupedMatch
from .models import BankRow, Event
from .subledger import Allocation


def trace(db, tenant, journal_id):
    checked = ledger.verification(db, tenant, journal_id)
    journal = checked["journal"]
    run = ledger.get_run(db, tenant, journal["run_id"])
    nodes = [{"id": journal_id, "kind": "journal", "label": journal["memo"], "detail": journal},
             {"id": run.id, "kind": "proposal", "label": f"Draft by {run.prepared_by}",
              "detail": {"digest": run.digest, "status": run.status}},
             {"id": "source", "kind": "source", "label": "Source evidence", "detail": run.evidence},
             {"id": "verification", "kind": "verification", "label": checked["status"],
              "detail": {"expected": checked["expected_digest"], "observed": checked["observed_digest"]}}]
    edges = [{"from": "source", "to": run.id, "relation": "supports"},
             {"from": run.id, "to": journal_id, "relation": "posted_as"},
             {"from": journal_id, "to": "verification", "relation": "checked_by"}]
    approval_events = db.scalars(select(Event).where(Event.tenant == tenant, Event.subject == run.id,
                                Event.action == "approved").order_by(Event.revision).limit(50))
    for event in approval_events:
        key = f"approval:{event.revision}"
        nodes.append({"id": key, "kind": "approval", "label": f"Approved by {event.actor}",
                      "detail": {"when": event.occurred, "digest": event.detail.get("digest")}})
        edges.append({"from": key, "to": run.id, "relation": "approved"})
    bank_reference = db.scalar(select(BankRow.reference).where(BankRow.tenant == tenant,
                                                                BankRow.matched_journal == journal_id))
    group = db.get(GroupedMatch, (tenant, journal_id))
    reference = bank_reference or (group.reference if group else None)
    if reference:
        nodes.append({"id": "bank", "kind": "bank", "label": reference, "detail": {"reference": reference}})
        edges.append({"from": "bank", "to": journal_id, "relation": "reconciled_to"})
    link = db.get(Allocation, (tenant, run.id))
    if link:
        nodes.append({"id": link.invoice_run, "kind": "invoice", "label": "Allocated invoice",
                      "detail": {"allocated_minor": link.amount}})
        edges.append({"from": journal_id, "to": link.invoice_run, "relation": "allocated_to"})
    return {"journal": journal_id, "currency": journal["currency"], "nodes": nodes, "edges": edges}
