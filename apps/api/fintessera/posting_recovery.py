"""Read persisted posting state before a human decides whether to resume."""

from time import time

from pydantic import ValidationError
from sqlalchemy import select

from . import ledger
from .models import Journal
from .schemas import Proposal


def assess(db, tenant, run_id):
    run = ledger.get_run(db, tenant, run_id)
    posted = db.scalar(select(Journal.id).where(Journal.tenant == tenant, Journal.run_id == run.id))
    result = {"run_id": run.id, "recorded_status": run.status, "journal_id": posted,
              "prepared_digest": run.digest, "authorization": "independent_approver"}

    def outcome(status, action, reason):
        return {**result, "status": status, "action": action, "reason": reason}

    if posted:
        verified = ledger.verification(db, tenant, posted)["status"] == "verified"
        if verified and run.status == "verified":
            return outcome("posted_verified", "retain_readback", "Posting is present and matches the approved entry.")
        return outcome("needs_investigation", "investigate_readback", "Persisted journal and run state do not agree.")
    if run.status == "verified":
        return outcome("needs_investigation", "investigate_missing_journal", "The run indicates a posting but no journal is visible.")
    if run.status in ("cancelled", "failed"):
        return outcome("inactive", "review_source", "Review the source and recorded failure before preparing a correction.")
    if ledger.digest(run.proposal) != run.digest:
        return outcome("blocked", "review_changed_proposal", "Proposal contents differ from the recorded digest.")
    try:
        ledger.validate_posting_inputs(db, run, Proposal.model_validate(run.proposal))
    except ledger.LedgerError as exc:
        return outcome("blocked", "review_current_inputs", str(exc))
    except (ValidationError, ValueError, TypeError, KeyError):
        return outcome("blocked", "review_current_inputs", "The saved posting inputs are incomplete or invalid.")
    if run.status == "approved" and run.expires and run.expires > int(time()):
        return outcome("approval_recorded", "review_with_approver", "The independent approver can review the approved entry and current posting window.")
    if run.status == "approved":
        return outcome("approval_expired", "obtain_new_approval", "A separate approver must renew approval for the current proposal.")
    return outcome("awaiting_approval", "review_draft", "Review the draft and obtain independent approval.")
