from dataclasses import dataclass
from collections import defaultdict
from datetime import date, timedelta
from typing import Callable
from time import perf_counter_ns

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .documents import bank_rows
from .ledger import LedgerError, report
from .models import BankRow, Identity, Journal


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
        DocumentReview.prepared_run.is_(None)).order_by(DocumentReview.created.desc()).limit(50)).all()
    issues = []
    for row in rows:
        fields = row.extraction["fields"]
        observed = {key: fields[key]["confidence"] for key in ("booked", "number", "currency", "total")
                    if fields[key]["confidence"] != "label_match"}
        issues.append({"document_id": row.id, "fields_to_check": observed, "notes": row.extraction["notes"]})
    return {"items": issues, "documents_in_scope": len(rows), "scanned_limit": 50, "escalate": bool(issues)}


def review_workflow_recovery(db, tenant):
    from .workflows import runs

    items = [{"execution": row["id"], "workflow": row["slug"], "next_checkpoint": row["checkpoint"],
              "state": row["status"]} for row in runs(db, tenant) if row["status"] in ("failed", "awaiting_review")]
    return {"items": items, "scanned_limit": 80, "escalate": bool(items)}


def review_duplicates(db, tenant):
    groups = defaultdict(list)
    rows = db.scalars(select(BankRow).where(BankRow.tenant == tenant)
                      .order_by(BankRow.booked.desc(), BankRow.reference).limit(200)).all()
    for row in rows:
        groups[(row.booked.isoformat(), row.amount, " ".join(row.memo.casefold().split()))].append(row.reference)
    candidates = [{"booked": booked, "amount_minor": amount, "references": references}
                  for (booked, amount, _), references in groups.items() if len(references) > 1]
    return {"candidates": candidates, "reviewed_rows": len(rows), "scanned_limit": 200,
            "scope": "Bank rows with the same date, signed amount and normalized memo",
            "escalate": bool(candidates)}


def review_report_evidence(db, tenant):
    from .evidence_graph import report_sources

    result = report_sources(db, tenant)
    totals = result["totals"]
    return {**result, "escalate": totals["debits"] != totals["credits"]}


def compare_expenses(db, tenant):
    latest = db.scalar(select(func.max(Journal.booked)).where(Journal.tenant == tenant))
    if latest is None or latest.year <= 1:
        return {"scope": "Latest month with postings", "drivers": [], "escalate": False}
    current_start = latest.replace(day=1)
    previous_end = current_start - timedelta(days=1)
    baseline_end = previous_end.replace(day=1) - timedelta(days=1)
    current, previous, baseline = (report(db, tenant, cutoff) for cutoff in (latest, previous_end, baseline_end))
    before = {item["code"]: item["balance"] for item in previous["accounts"]}
    opening = {item["code"]: item["balance"] for item in baseline["accounts"]}
    drivers = []
    for account in current["accounts"]:
        if account["type"] == "expense":
            code = account["code"]
            current_period = account["balance"] - before[code]
            previous_period = before[code] - opening[code]
            if current_period != previous_period:
                drivers.append({"account": code, "name": account["account"], "current_minor": current_period,
                                "previous_minor": previous_period, "change_minor": current_period - previous_period})
    return {"currency": current["currency"], "current_through": latest.isoformat(),
            "current_from": current_start.isoformat(), "previous_from": previous_end.replace(day=1).isoformat(),
            "previous_through": previous_end.isoformat(), "scope": "Latest posted month to date versus previous full month",
            "drivers": sorted(drivers, key=lambda row: (-abs(row["change_minor"]), row["account"])),
            "escalate": False}


def review_foreign_exposure(db, tenant):
    from .subledger import active_allocations, invoice_balances

    rows = []
    for invoice in invoice_balances(db, tenant):
        if not invoice.get("fx") or invoice["remaining"] <= 0:
            continue
        quote = invoice["fx"]
        allocations = list(active_allocations(db, tenant, invoice["id"]))
        comparable = all(run.evidence["kind"] == "fx_payment" for run in allocations)
        settled = sum(run.evidence["settlement"]["original_minor"]
                      for run in allocations if run.evidence["kind"] == "fx_payment")
        rows.append({"invoice": invoice["id"], "number": invoice["number"], "direction": invoice["direction"],
                     "currency": quote["rate"]["currency"], "original_precision": quote["original_precision"],
                     "remaining_original_minor": quote["original_minor"] - settled if comparable else None,
                     "remaining_inr_minor": invoice["remaining"], "legacy_allocation_review": not comparable})
    return {"items": rows, "scanned_limit": 200, "escalate": any(row["legacy_allocation_review"] for row in rows)}


def review_credit_register(db, tenant):
    from .credits import CONTROL, balances

    expected = defaultdict(int)
    items = balances(db, tenant, date.max)
    for item in items:
        expected[item.direction] += item.remaining_minor
    observed = {row["code"]: row["balance"] for row in report(db, tenant)["accounts"]}
    controls = [
        {"direction": direction, "account": code, "available_minor": expected[direction],
         "ledger_minor": observed.get(code, 0)}
        for direction, (code, _, _) in CONTROL.items()
    ]
    return {"currency": "INR", "sources": len(items), "controls": controls,
            "escalate": any(row["available_minor"] != row["ledger_minor"] for row in controls)
            or any(item.remaining_minor < 0 for item in items)}


def verify_posted_sources(db, tenant):
    from .ledger import verification

    ids = db.scalars(select(Journal.id).where(Journal.tenant == tenant)
                     .order_by(Journal.booked.desc(), Journal.id).limit(30)).all()
    checks = [verification(db, tenant, identifier) for identifier in ids]
    verified = sum(check["status"] == "verified" for check in checks)
    return {"scanned_limit": 30, "verified": verified,
            "findings": [{"journal": check["journal"]["id"], "status": check["status"],
                          "approved_digest": check["expected_digest"], "persisted_digest": check["observed_digest"]}
                         for check in checks], "escalate": verified != len(checks)}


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
    "duplicate-review": Agent("Find bank rows with the same date, amount and normalized description",
                               "find_duplicate_bank_rows", review_duplicates),
    "report-evidence": Agent("Connect report balances to their contributing posted journals",
                               "get_report_evidence", review_report_evidence),
    "expense-movement": Agent("Explain changes in posted expenses between the latest and previous accounting months",
                              "compare_monthly_expenses", compare_expenses),
    "foreign-exposure": Agent("Read outstanding original currency and INR carrying amounts on foreign invoices",
                               "review_foreign_exposure", review_foreign_exposure),
    "source-integrity": Agent("Verify recent posted journal lines against approved proposal digests",
                               "verify_recent_journals", verify_posted_sources),
    "credit-register-review": Agent("Reconcile advances and credit notes with their control accounts",
                                    "review_credit_register", review_credit_register),
}


def catalog():
    return [{"id": id, "purpose": agent.purpose, "required_inputs": ["authenticated_workspace"],
             "allowed_tools": [agent.tool], "permissions": ["ledger:read"]} for id, agent in AGENTS.items()]


def run(db: Session, actor: Identity, name: str):
    return run_for_workspace(db, actor.tenant, name)


def run_for_workspace(db: Session, tenant: str, name: str):
    agent = AGENTS.get(name)
    if agent is None:
        raise LedgerError("Agent not found", 404)
    start = perf_counter_ns()
    result = agent.evaluate(db, tenant)
    return {"agent": name, "tool": agent.tool, "provider": "deterministic", "model_calls": 0,
            "elapsed_ms": round((perf_counter_ns() - start) / 1e6, 2), "result": result}
