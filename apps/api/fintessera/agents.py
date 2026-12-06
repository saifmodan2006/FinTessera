from dataclasses import dataclass
from typing import Callable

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
                   "suggestions": row["suggestions"]}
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


AGENTS = {
    "bank-reconciliation": Agent("Review unmatched bank rows and exact suggestions", "bank_rows", review_cash),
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
    return {"agent": name, "tool": agent.tool, "provider": "deterministic", "model_calls": 0,
            "result": agent.evaluate(db, actor.tenant)}
