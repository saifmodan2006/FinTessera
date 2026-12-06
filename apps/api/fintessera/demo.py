from datetime import date

from .ledger import approve, execute, prepare, token_hash
from .models import Account, Identity, Period, Workspace
from .schemas import Proposal
from .documents import import_csv

DEMO_BANK = b"""reference,booked,amount,memo
BANK-017,2026-07-05,4500.00,Studio Kaveri partial payment
BANK-018,2026-07-06,-2100.00,Unidentified card settlement
BANK-019,2026-07-07,730.00,Missing bank transfer
"""

DEMO_TOKENS = {
    "demo-preparer": ("paper-and-ink", "preparer"),
    "demo-approver": ("second-pair-of-eyes", "approver"),
    "demo-reader": ("ledger-reader", "reader"),
}


def seed(db):
    if db.get(Workspace, "riverstone"):
        return
    for tenant, name in (("riverstone", "Riverstone Studio"), ("seabrook", "Seabrook Workshop")):
        db.add(Workspace(id=tenant, name=name, currency="INR", synthetic=True))
        db.flush()
        db.add(Period(tenant=tenant, start=date(2026, 4, 1), end=date(2027, 3, 31), locked=False))
        for code, label, kind in (
            ("1000", "Operating bank", "asset"), ("1100", "Trade receivables", "asset"),
            ("2000", "Trade payables", "liability"), ("3000", "Owner capital", "equity"),
            ("4000", "Sales revenue", "revenue"), ("5000", "Operating expenses", "expense"),
        ):
            db.add(Account(tenant=tenant, code=code, name=label, kind=kind))
    for name, (token, role) in DEMO_TOKENS.items():
        db.add(Identity(tenant="riverstone", token_hash=token_hash(token), role=role, name=name))
    db.add(Identity(tenant="seabrook", token_hash=token_hash("another-workspace"),
                    role="reader", name="seabrook-reader"))
    db.flush()
    preparer = db.get(Identity, token_hash(DEMO_TOKENS["demo-preparer"][0]))
    approver = db.get(Identity, token_hash(DEMO_TOKENS["demo-approver"][0]))
    for ref, booked, memo, dr, cr, amount in (
        ("opening", "2026-04-01", "Opening bank balance", "1000", "3000", 2_500_000),
        ("SI-007", "2026-07-01", "Studio Kaveri design invoice", "1100", "4000", 1_850_000),
        ("PI-011", "2026-07-02", "Sundial Paper supply invoice", "5000", "2000", 645_000),
        ("RC-002", "2026-07-04", "Studio Kaveri partial receipt", "1000", "1100", 450_000),
    ):
        proposal = Proposal(booked=booked, memo=memo,
                            lines=[{"account": dr, "debit": amount}, {"account": cr, "credit": amount}])
        run = prepare(db, preparer, f"seed:{ref}", proposal, {"kind": "synthetic", "reference": ref})
        token, _ = approve(db, approver, run.id, run.digest)
        execute(db, approver, run.id, token)
    import_csv(db, preparer, DEMO_BANK)
