"""Trace a posted journal to its review, approvals and payment or bank links."""

from datetime import date

from sqlalchemy import and_, func, select

from . import ledger
from .bank_feed import GroupedMatch
from .bank_reconciliation import JournalClaim, read_batch
from .models import BankRow, Event, Journal, Line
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
    if run.evidence.get("kind") == "close_adjustment":
        workflow = run.evidence["workflow_run"]
        nodes.append({"id": workflow, "kind": "close_package", "label": "Month-end preparation",
                      "detail": {"snapshot_sha256": run.evidence["close_snapshot_sha256"],
                                 "package_path": f"/workflow-runs/{workflow}/close-package"}})
        edges.append({"from": workflow, "to": run.id, "relation": "prepared_from"})
    if review_id := run.evidence.get("review_id"):
        observed = run.evidence.get("observations", {}).get("fields", {})
        nodes.append({"id": review_id, "kind": "document_review", "label": "Reviewed source document",
                      "detail": {"sha256": run.evidence.get("sha256"),
                                 "corrected_fields": run.evidence.get("corrected_fields", [])}})
        edges.append({"from": review_id, "to": run.id, "relation": "prepared_from"})
        for field, detail in sorted(observed.items()):
            field_id = f"{review_id}:{field}"
            nodes.append({"id": field_id, "kind": "extracted_field", "label": field,
                          "detail": {"observation": detail, "reviewed_value": run.evidence["fields"].get(field)}})
            edges.append({"from": review_id, "to": field_id, "relation": "extracted"})
            edges.append({"from": field_id, "to": run.id, "relation": "reviewed_for"})
    if original := journal["reversal_of"]:
        nodes.append({"id": original, "kind": "journal", "label": "Reversed journal",
                      "detail": {"trace_path": f"/journals/{original}/evidence-graph"}})
        edges.append({"from": journal_id, "to": original, "relation": "reverses"})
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
    claim = db.get(JournalClaim, (tenant, journal_id))
    if claim:
        batch = read_batch(db, tenant, claim.batch_id)
        nodes.append({"id": claim.batch_id, "kind": "bank_batch", "label": "Approved bank reconciliation", "detail": batch})
        edges.append({"from": claim.batch_id, "to": journal_id, "relation": "reconciled_to"})
    link = db.get(Allocation, (tenant, run.id))
    if link:
        nodes.append({"id": link.invoice_run, "kind": "invoice", "label": "Allocated invoice",
                      "detail": {"allocated_minor": link.amount}})
        edges.append({"from": journal_id, "to": link.invoice_run, "relation": "allocated_to"})
    if credit_id := run.evidence.get("credit_id"):
        credit = ledger.get_run(db, tenant, credit_id)
        related = db.scalar(select(Journal.id).where(Journal.tenant == tenant, Journal.run_id == credit.id))
        nodes.append({"id": related, "kind": "credit_source", "label": credit.proposal["memo"],
                      "detail": credit.evidence})
        edges.append({"from": journal_id, "to": related, "relation": "consumes_credit"})
    if invoice_id := run.evidence.get("original_invoice_id"):
        invoice = ledger.get_run(db, tenant, invoice_id)
        nodes.append({"id": invoice_id, "kind": "invoice", "label": invoice.proposal["memo"],
                      "detail": {"reference": invoice.evidence["fields"]["number"]}})
        edges.append({"from": journal_id, "to": invoice_id, "relation": "credits_invoice"})
    if run.evidence.get("kind") == "fx_payment":
        nodes.append({"id": "exchange", "kind": "fx_settlement", "label": "Dated FX settlement",
                      "detail": {"quote": run.evidence["settlement"], "invoice_rate": run.evidence["invoice_rate"],
                                 "carrying_minor": run.evidence["amount"],
                                 "realized_gain_loss_minor": run.evidence["realized_gain_loss_minor"]}})
        edges.append({"from": journal_id, "to": "exchange", "relation": "valued_at"})
    return {"journal": journal_id, "currency": journal["currency"], "nodes": nodes, "edges": edges}


def report_sources(db, tenant, through=None):
    totals = ledger.report(db, tenant, through)
    contributions = (select(Line.account, Journal.id, Journal.booked,
                            func.sum(Line.debit), func.sum(Line.credit))
                     .join(Journal, and_(Journal.tenant == Line.tenant, Journal.id == Line.journal_id))
                     .where(Line.tenant == tenant, Journal.booked <= (through or date.max))
                     .group_by(Line.account, Journal.id, Journal.booked)
                     .order_by(Journal.booked.desc(), Journal.id, Line.account))
    rows = db.execute(contributions.limit(101)).all()
    return {"totals": totals, "contribution_limit": 100, "truncated": len(rows) > 100,
            "contributions": [{"account": account, "journal": journal, "booked": booked.isoformat(),
                               "debit_minor": int(debit), "credit_minor": int(credit),
                               "trace_path": f"/journals/{journal}/evidence-graph"}
                              for account, journal, booked, debit, credit in rows[:100]]}
