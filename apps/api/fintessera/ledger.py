from datetime import date
from hashlib import sha256
import json
from secrets import token_urlsafe, compare_digest
from time import time
from uuid import uuid4

from sqlalchemy import and_, func, select, update

from .models import Account, Event, Identity, Journal, Line, Period, Run, Workspace
from .schemas import Proposal


class LedgerError(ValueError):
    def __init__(self, message, status=422):
        super().__init__(message)
        self.status = status


def digest(value):
    return sha256(json.dumps(value, ensure_ascii=True, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def token_hash(token):
    return sha256(token.encode()).hexdigest()


def authenticate(db, token, *, demo=True, legacy=True, api_only=False):
    from .access import session_principal

    if not 1 <= len(token) <= 160:
        raise LedgerError("A valid workspace credential is required", 401)
    hashed = token_hash(token)
    principal = session_principal(db, hashed, api_only=api_only)
    if principal is not None:
        return principal
    identity = db.get(Identity, hashed)
    if identity is not None:
        workspace = db.get(Workspace, identity.tenant)
        if (workspace.synthetic and demo) or (not workspace.synthetic and legacy):
            return identity
    raise LedgerError("A valid workspace credential is required", 401)


def require(actor, role):
    if actor.role != role:
        raise LedgerError(f"This action requires the {role} role", 403)


def lock_workspace(db, tenant):
    return db.execute(update(Workspace).where(Workspace.id == tenant)
                      .values(revision=Workspace.revision + 1).returning(Workspace.revision)).scalar_one()


def audit(db, actor, revision, action, subject, **detail):
    db.add(Event(tenant=actor.tenant, revision=revision, actor=actor.name, action=action,
                 subject=subject, occurred=int(time()), detail=detail))


def check_period(db, tenant, booked):
    period = db.scalar(select(Period).where(Period.tenant == tenant,
                       Period.start <= booked, Period.end >= booked))
    if period is None or period.locked:
        raise LedgerError("Posting date must be in an open period", 409)


def validate(db, tenant, proposal):
    check_period(db, tenant, proposal.booked)
    if proposal.currency != db.get(Workspace, tenant).currency:
        raise LedgerError("Currency must match the workspace")
    codes = {line.account for line in proposal.lines}
    known = set(db.scalars(select(Account.code).where(Account.tenant == tenant, Account.code.in_(codes))))
    if missing := codes - known:
        raise LedgerError(f"Unknown accounts: {', '.join(sorted(missing))}")


def simulate(db, tenant, proposal):
    validate(db, tenant, proposal)
    prior = report(db, tenant, proposal.booked)
    balances = {row["code"]: row for row in prior["accounts"]}
    affected = {}
    changes = {"asset": 0, "liability": 0, "equity": 0, "revenue": 0, "expense": 0}
    for line in proposal.lines:
        kind = balances[line.account]["type"]
        sign = 1 if kind in ("asset", "expense") else -1
        delta = sign * (line.debit - line.credit)
        changes[kind] += delta
        affected[line.account] = affected.get(line.account, 0) + delta
    return {"currency": proposal.currency, "changes": changes,
            "through": proposal.booked.isoformat(),
            "accounts": [{"code": code, "before": balances[code]["balance"],
                          "change": delta, "after": balances[code]["balance"] + delta}
                         for code, delta in sorted(affected.items())],
            "profit_change": changes["revenue"] - changes["expense"],
            "debits": sum(line.debit for line in proposal.lines),
            "credits": sum(line.credit for line in proposal.lines),
            "digest": digest(proposal.model_dump(mode="json"))}


def prepare(db, actor, source, proposal, evidence, reversal_of=None):
    require(actor, "preparer")
    revision = lock_workspace(db, actor.tenant)
    validate(db, actor.tenant, proposal)
    from .credits import RESERVED
    from .fixed_assets import require_bookkeeping_path as require_asset_path
    from .inventory import require_bookkeeping_path as require_inventory_path

    require_asset_path(db, actor.tenant, proposal, evidence, reversal_of)
    require_inventory_path(db, actor.tenant, proposal, evidence, reversal_of)
    if (not reversal_of and any(line.account in RESERVED for line in proposal.lines)
            and evidence.get("kind") not in ("credit_source", "credit_application", "advance_refund")):
        raise LedgerError("Use the credit workflow for advances and credits control accounts", 409)
    if db.scalar(select(Run.id).where(Run.tenant == actor.tenant, Run.source == source)):
        raise LedgerError("Source already exists in this workspace", 409)
    content = proposal.model_dump(mode="json")
    run = Run(tenant=actor.tenant, id=str(uuid4()), source=source, evidence=evidence,
              proposal=content, digest=digest(content), status="pending", prepared_by=actor.name,
              created=int(time()), reversal_of=reversal_of)
    db.add(run)
    audit(db, actor, revision, "prepared", run.id, digest=run.digest, source=source)
    return run


def get_run(db, tenant, run_id):
    run = db.get(Run, (tenant, run_id))
    if run is None:
        raise LedgerError("Run not found", 404)
    return run


def approve(db, actor, run_id, reviewed_digest):
    require(actor, "approver")
    revision = lock_workspace(db, actor.tenant)
    run = get_run(db, actor.tenant, run_id)
    now = int(time())
    expired = run.status == "approved" and run.expires <= now
    if (run.status != "pending" and not expired) or run.prepared_by == actor.name:
        raise LedgerError("Run is unavailable for approval", 409)
    if not compare_digest(run.digest, reviewed_digest):
        raise LedgerError("Approved preview digest does not match", 409)
    validate(db, actor.tenant, Proposal.model_validate(run.proposal))
    token = token_urlsafe(32)
    run.status = "approved"
    run.approved_by = actor.name
    run.approval_hash = token_hash(token)
    run.expires = now + 600
    audit(db, actor, revision, "approved", run.id, digest=run.digest, expires=run.expires)
    return token, run.expires


def cancel(db, actor, run_id):
    require(actor, "preparer")
    revision = lock_workspace(db, actor.tenant)
    run = get_run(db, actor.tenant, run_id)
    if run.status != "pending":
        raise LedgerError("Only pending runs can be cancelled", 409)
    run.status = "cancelled"
    audit(db, actor, revision, "cancelled", run.id)
    return run


def readback(db, tenant, journal_id):
    journal = db.get(Journal, (tenant, journal_id))
    if journal is None:
        raise LedgerError("Journal not found", 404)
    lines = db.scalars(select(Line).where(Line.tenant == tenant,
                       Line.journal_id == journal_id).order_by(Line.position)).all()
    return {"id": journal.id, "run_id": journal.run_id, "source": journal.source,
            "reversal_of": journal.reversal_of, "booked": journal.booked.isoformat(),
            "memo": journal.memo, "currency": journal.currency,
            "lines": [{"account": line.account, "debit": line.debit, "credit": line.credit} for line in lines]}


def verification(db, tenant, journal_id):
    observed = readback(db, tenant, journal_id)
    run = get_run(db, tenant, observed["run_id"])
    content = {key: observed[key] for key in ("booked", "memo", "currency", "lines")}
    actual = digest(content)
    matches = (actual == run.digest and run.source == observed["source"]
               and run.reversal_of == observed["reversal_of"])
    return {"status": "verified" if matches else "failed", "expected_digest": run.digest,
            "observed_digest": actual, "journal": observed, "source_evidence": run.evidence,
            "prepared_by": run.prepared_by, "approved_by": run.approved_by}


def validate_posting_inputs(db, run, proposal):
    from .bank_reconciliation import journal_claimed
    from .credits import validate_posting as validate_credit
    from .fixed_assets import require_bookkeeping_path as require_asset_path, validate_posting as validate_asset
    from .inventory import require_bookkeeping_path as require_inventory_path, validate_posting as validate_inventory
    from .foreign_bank import validate_posting as validate_foreign_bank
    from .subledger import validate_posting

    validate(db, run.tenant, proposal)
    validate_posting(db, run, proposal)
    validate_credit(db, run, proposal)
    require_asset_path(db, run.tenant, proposal, run.evidence, run.reversal_of)
    validate_asset(db, run, proposal)
    require_inventory_path(db, run.tenant, proposal, run.evidence, run.reversal_of)
    validate_inventory(db, run, proposal)
    validate_foreign_bank(db, run, proposal)
    if run.evidence.get("kind") == "close_adjustment":
        from .workflows import close_package, get_run as get_workflow_run

        workflow_run = get_workflow_run(db, run.tenant, run.evidence["workflow_run"])
        package = close_package(db, run.tenant, workflow_run)
        if (package["status"] not in ("awaiting_review", "completed")
                or package["packet"]["snapshot_sha256"] != run.evidence["close_snapshot_sha256"]):
            raise LedgerError("The adjustment's close snapshot is outdated. Prepare a new draft for review", 409)
    if run.reversal_of and journal_claimed(db, run.tenant, run.reversal_of):
        raise LedgerError("Release the bank reconciliation before reversing this journal", 409)


def execute(db, actor, run_id, token):
    from .inventory import record_posting as record_inventory

    require(actor, "approver")
    revision = lock_workspace(db, actor.tenant)
    run = get_run(db, actor.tenant, run_id)
    if run.status != "approved":
        raise LedgerError("Run has no unused approval", 409)
    if (run.expires <= int(time()) or run.approved_by != actor.name
            or not compare_digest(run.approval_hash, token_hash(token))):
        raise LedgerError("Approval is invalid or expired", 403)
    if digest(run.proposal) != run.digest:
        raise LedgerError("Proposal changed after approval", 409)
    proposal = Proposal.model_validate(run.proposal)
    validate_posting_inputs(db, run, proposal)
    journal = Journal(tenant=actor.tenant, id=str(uuid4()), run_id=run.id, source=run.source,
                      booked=proposal.booked, memo=proposal.memo,
                      currency=proposal.currency, reversal_of=run.reversal_of)
    db.add(journal)
    db.flush()
    db.add_all(Line(tenant=actor.tenant, journal_id=journal.id, position=i, **line.model_dump())
               for i, line in enumerate(proposal.lines))
    db.flush()
    result = verification(db, actor.tenant, journal.id)
    if result["status"] != "verified":
        raise LedgerError("Posting rolled back after a readback mismatch", 409)
    record_inventory(db, run, journal, revision)
    run.status, run.approval_hash = "verified", None
    audit(db, actor, revision, "posted_verified", run.id, journal_id=journal.id, digest=run.digest)
    return result


def reverse(db, actor, journal_id, booked):
    original = readback(db, actor.tenant, journal_id)
    if original["reversal_of"]:
        raise LedgerError("Use an adjustment to correct a reversal", 409)
    if booked < date.fromisoformat(original["booked"]):
        raise LedgerError("Reversal cannot precede the original")
    lines = [dict(account=line["account"], debit=line["credit"], credit=line["debit"])
             for line in original["lines"]]
    proposal = Proposal(booked=booked, memo=f"Reversal of {journal_id}",
                        currency=original["currency"], lines=lines)
    return prepare(db, actor, f"reversal:{journal_id}", proposal,
                   {"kind": "reversal", "original": journal_id}, reversal_of=journal_id)


def chart(db, tenant):
    return db.scalars(select(Account).where(Account.tenant == tenant).order_by(Account.code)).all()


def report(db, tenant, through=None):
    through = through or date.max
    totals = (select(Line.account.label("code"), func.sum(Line.debit).label("debit"),
                     func.sum(Line.credit).label("credit"))
              .join(Journal, and_(Journal.tenant == Line.tenant, Journal.id == Line.journal_id))
              .where(Line.tenant == tenant, Journal.booked <= through)
              .group_by(Line.account).subquery())
    rows = db.execute(select(Account, func.coalesce(totals.c.debit, 0), func.coalesce(totals.c.credit, 0))
                      .outerjoin(totals, totals.c.code == Account.code)
                      .where(Account.tenant == tenant).order_by(Account.code))
    items, changes = [], dict.fromkeys(("asset", "liability", "equity", "revenue", "expense"), 0)
    for account, debit, credit in rows:
        debit, credit = int(debit), int(credit)
        net = debit - credit if account.kind in ("asset", "expense") else credit - debit
        items.append({"code": account.code, "account": account.name, "type": account.kind,
                      "debit": debit, "credit": credit, "balance": net})
        changes[account.kind] += net
    return {"currency": db.get(Workspace, tenant).currency,
            "through": through.isoformat() if through != date.max else None, "accounts": items,
            "debits": sum(item["debit"] for item in items), "credits": sum(item["credit"] for item in items),
            "profit": changes["revenue"] - changes["expense"], **changes}
