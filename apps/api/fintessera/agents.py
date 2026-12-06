from dataclasses import dataclass
from typing import Callable
from time import perf_counter_ns

from sqlalchemy.orm import Session

from .documents import bank_rows
from .ledger import LedgerError, report
from .models import Identity


@dataclass(frozen=True)
class Agent:
    purpose: str
    tool: str
    evaluate: Callable[[Session, str], dict]


def review_cash(db, tenant):
    rows = bank_rows(db, tenant)
    exceptions = [{"reference": row["reference"], "state": row["status"],
                   "suggestions": row["suggestions"], "groups": row["groups"]}
                  for row in rows if row["status"] != "Matched"]
    return {"reviewed_rows": len(rows), "exceptions": exceptions,
            "escalate": bool(exceptions)}


def review_trial_balance(db, tenant):
    totals = report(db, tenant)
    balanced = totals["debits"] == totals["credits"]
    return {"currency": totals["currency"], "debits": totals["debits"],
            "credits": totals["credits"], "balanced": balanced, "escalate": not balanced}


def summarize_financials(db, tenant):
    totals = report(db, tenant)
    equity = totals["equity"] + totals["profit"]
    consistent = totals["asset"] == totals["liability"] + equity
    return {key: totals[key] for key in ("currency", "revenue", "expense", "profit", "asset", "liability")} | {
        "equity_including_income": equity, "equation_balances": consistent, "escalate": not consistent}


def outgoing(db, tenant):
    return outstanding(db, tenant, "purchase")


def incoming(db, tenant):
    return outstanding(db, tenant, "sale")


def outstanding(db, tenant, side):
    from .subledger import invoice_balances

    invoices = [row for row in invoice_balances(db, tenant) if row["direction"] == side and row["remaining"] > 0]
    return {"rows_in_scope": invoices, "scanned_limit": 200,
            "outstanding_minor_in_scope": sum(row["remaining"] for row in invoices), "escalate": bool(invoices)}


def close_readiness(db, tenant):
    from .exceptions import inbox

    items = inbox(db, tenant)
    trial = review_trial_balance(db, tenant)
    return {"trial_balanced": trial["balanced"], "review_queue_rows": len(items), "queue_scope": "bounded",
            "escalate": not trial["balanced"] or bool(items)}


def review_intake(db, tenant):
    from sqlalchemy import select
    from .intake import DocumentReview

    rows = db.scalars(select(DocumentReview).where(DocumentReview.tenant == tenant,
        DocumentReview.prepared_run.is_(None)).order_by(DocumentReview.created.desc()).limit(50))
    issues = []
    for row in rows:
        fields = row.extraction["fields"]
        observed = {key: fields[key]["confidence"] for key in ("booked", "number", "currency", "total")
                    if fields[key]["confidence"] != "label_match"}
        issues.append({"document_id": row.id, "fields_to_check": observed, "notes": row.extraction["notes"]})
    return {"items": issues, "scanned_limit": 50, "escalate": bool(issues)}


def review_workflow_recovery(db, tenant):
    from .workflows import runs

    items = [{"execution": row["id"], "workflow": row["slug"], "next_checkpoint": row["checkpoint"],
              "state": row["status"]} for row in runs(db, tenant) if row["status"] in ("failed", "awaiting_review")]
    return {"items": items, "scanned_limit": 80, "escalate": bool(items)}


AGENTS = {
    "invoice-intake": Agent("Review unresolved document extraction evidence", "document_review_queue", review_intake),
    "workflow-recovery": Agent("Inspect failed or human-blocked workflows", "workflow_recovery", review_workflow_recovery),
    "bank-reconciliation": Agent("Review unmatched bank rows and exact suggestions", "bank_rows", review_cash),
    "accounts-payable": Agent("Inspect outstanding posted supplier invoices", "invoice_balances", outgoing),
    "accounts-receivable": Agent("Inspect outstanding posted customer invoices", "invoice_balances", incoming),
    "month-end-review": Agent("Collect the trial balance and outstanding review items", "close_checklist", close_readiness),
    "audit": Agent("Check the debit-credit invariant in persisted books", "trial_balance", review_trial_balance),
    "financial-reporting": Agent("Summarize posted financial results and check the accounting equation",
                                 "financial_report", summarize_financials),
}


def catalog():
    return [{"id": id, "purpose": agent.purpose, "required_inputs": ["authenticated_workspace"],
             "allowed_tools": [agent.tool], "permissions": ["ledger:read"]} for id, agent in AGENTS.items()]


def run(db: Session, actor: Identity, name: str):
    agent = AGENTS.get(name)
    if agent is None:
        raise LedgerError("Agent not found", 404)
    start = perf_counter_ns()
    result = agent.evaluate(db, actor.tenant)
    return {"agent": name, "tool": agent.tool, "provider": "deterministic", "model_calls": 0,
            "elapsed_ms": round((perf_counter_ns() - start) / 1e6, 2), "result": result}
