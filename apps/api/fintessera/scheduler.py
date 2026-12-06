"""Persisted interval schedules and bounded read-side job execution."""

import logging
import os
from time import time, sleep
from typing import Annotated
from uuid import uuid4

from pydantic import Field
from sqlalchemy import BigInteger, Boolean, ForeignKeyConstraint, Integer, String, and_, select
from sqlalchemy.orm import Mapped, mapped_column

from . import access, ledger, workflows
from .db import database
from .models import Base, Identity, Workspace
from .schemas import Input

LOG = logging.getLogger(__name__)
BATCH_SIZE = 20
MAX_ATTEMPTS = 3


class Schedule(Base):
    __tablename__ = "workflow_schedules"
    tenant: Mapped[str] = mapped_column(String(40), primary_key=True)
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    slug: Mapped[str] = mapped_column(String(60))
    version: Mapped[int] = mapped_column(Integer)
    owner: Mapped[str] = mapped_column(String(80))
    every_seconds: Mapped[int] = mapped_column(Integer)
    next_due: Mapped[int] = mapped_column(BigInteger, index=True)
    enabled: Mapped[bool] = mapped_column(Boolean)
    last_run: Mapped[str | None] = mapped_column(String(36))
    __table_args__ = (
        ForeignKeyConstraint(["tenant", "slug", "version"], ["workflow_versions.tenant", "workflow_versions.slug", "workflow_versions.version"]),
        ForeignKeyConstraint(["tenant", "last_run"], ["workflow_runs.tenant", "workflow_runs.id"]),
    )


class ScheduledExecution(Base):
    __tablename__ = "workflow_executions_scheduled"
    tenant: Mapped[str] = mapped_column(String(40), primary_key=True)
    run_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    schedule_id: Mapped[str] = mapped_column(String(36))
    failures: Mapped[int] = mapped_column(Integer)
    retry_after: Mapped[int] = mapped_column(BigInteger)
    __table_args__ = (
        ForeignKeyConstraint(["tenant", "run_id"], ["workflow_runs.tenant", "workflow_runs.id"]),
        ForeignKeyConstraint(["tenant", "schedule_id"], ["workflow_schedules.tenant", "workflow_schedules.id"]),
    )


class Scheduling(Input):
    every_seconds: Annotated[int, Field(strict=True, ge=60, le=2678400)]


def describe(row):
    return {name: getattr(row, name) for name in
            ("id", "slug", "version", "owner", "every_seconds", "next_due", "enabled", "last_run")}


def list_schedules(db, tenant):
    return [describe(row) for row in db.scalars(select(Schedule).where(Schedule.tenant == tenant)
                                                  .order_by(Schedule.next_due, Schedule.id).limit(100))]


def register(db, actor, slug, version, settings):
    ledger.require(actor, "preparer")
    revision = ledger.lock_workspace(db, actor.tenant)
    if db.get(workflows.WorkflowVersion, (actor.tenant, slug, version)) is None:
        raise ledger.LedgerError("Workflow version not found", 404)
    row = Schedule(tenant=actor.tenant, id=str(uuid4()), slug=slug, version=version, owner=actor.name,
                   every_seconds=settings.every_seconds, next_due=int(time()) + settings.every_seconds,
                   enabled=True, last_run=None)
    db.add(row)
    ledger.audit(db, actor, revision, "schedule_created", row.id, slug=slug, version=version)
    return describe(row)


def disable(db, actor, schedule_id):
    ledger.require(actor, "preparer")
    revision = ledger.lock_workspace(db, actor.tenant)
    row = db.get(Schedule, (actor.tenant, schedule_id))
    if row is None or row.owner != actor.name:
        raise ledger.LedgerError("Owned workflow schedule not found", 404)
    row.enabled = False
    ledger.audit(db, actor, revision, "schedule_disabled", row.id)
    return describe(row)


def preparer(db, tenant, username, demo, legacy):
    workspace = db.get(Workspace, tenant)
    if workspace.synthetic and not demo:
        return None
    member = db.get(access.Member, (tenant, username))
    if member is not None:
        if not member.enabled or member.role != "accountant":
            return None
        return access.Principal(tenant, username, "preparer", "", "scheduler", member.role)
    if legacy or workspace.synthetic:
        return db.scalar(select(Identity).where(Identity.tenant == tenant, Identity.name == username,
                                                Identity.role == "preparer"))
    return None


def admit(db, key, now, demo, legacy):
    ledger.lock_workspace(db, key[0])
    row = db.get(Schedule, key)
    if row is None or not row.enabled or row.next_due > now:
        return
    actor = preparer(db, row.tenant, row.owner, demo, legacy)
    if actor is None:
        row.enabled = False
        return
    # Coalesce downtime to one run and avoid piling up overlapping review packets.
    row.next_due += (((now - row.next_due) // row.every_seconds) + 1) * row.every_seconds
    if row.last_run:
        last = db.get(workflows.WorkflowRun, (row.tenant, row.last_run))
        if last.status in ("ready", "awaiting_review"):
            return
    run = workflows.start(db, actor, row.slug, row.version)
    db.flush()
    row.last_run = run["id"]
    db.add(ScheduledExecution(tenant=row.tenant, run_id=row.last_run, schedule_id=row.id,
                              failures=0, retry_after=now))


def dispatch(db, key, now, demo, legacy):
    ledger.lock_workspace(db, key[0])
    job = db.get(ScheduledExecution, key)
    run = db.get(workflows.WorkflowRun, key)
    if run.status != "ready" or job.retry_after > now:
        return
    schedule = db.get(Schedule, (job.tenant, job.schedule_id))
    actor = preparer(db, run.tenant, run.owner, demo, legacy)
    if actor is None or not schedule.enabled or now - run.updated > 900:
        run.status = "failed"
        run.updated = now
        run.results = [*run.results, {"kind": "scheduler_failure", "actor": "scheduler",
                                     "checkpoint": run.checkpoint, "result": {"reason": "authorization, schedule or deadline"}}]
        return
    try:
        with db.begin_nested():
            workflows.advance(db, actor, run.id, run.checkpoint)
    except ledger.LedgerError:
        job.failures += 1
        job.retry_after = now + 10 * job.failures
        if job.failures >= MAX_ATTEMPTS:
            run.status = "failed"
            run.updated = now
            run.results = [*run.results, {"kind": "scheduler_failure", "actor": "scheduler",
                                         "checkpoint": run.checkpoint, "result": {"reason": "checkpoint rejected"}}]
    else:
        job.failures = 0


def tick(sessions, now=None, *, demo=True, legacy=True):
    now = int(time()) if now is None else now
    with sessions() as db:
        due = db.execute(select(Schedule.tenant, Schedule.id).where(Schedule.enabled.is_(True),
                         Schedule.next_due <= now).order_by(Schedule.next_due).limit(BATCH_SIZE)).all()
    for key in due:
        with sessions.begin() as db:
            admit(db, tuple(key), now, demo, legacy)
    with sessions() as db:
        work = db.execute(select(ScheduledExecution.tenant, ScheduledExecution.run_id)
            .join(workflows.WorkflowRun, and_(workflows.WorkflowRun.tenant == ScheduledExecution.tenant,
                                              workflows.WorkflowRun.id == ScheduledExecution.run_id))
            .where(ScheduledExecution.retry_after <= now, workflows.WorkflowRun.status == "ready")
            .order_by(workflows.WorkflowRun.updated).limit(BATCH_SIZE)).all()
    for key in work:
        with sessions.begin() as db:
            dispatch(db, tuple(key), now, demo, legacy)


def main():
    logging.basicConfig(level=logging.INFO)
    _, sessions = database()
    demo = os.environ.get("FINTESSERA_DEMO") == "1"
    legacy = os.environ.get("FINTESSERA_DISABLE_LEGACY_CREDENTIALS") != "1"
    while True:
        try:
            tick(sessions, demo=demo, legacy=legacy)
        except Exception as exc:
            LOG.error("Scheduler polling failed (%s)", type(exc).__name__)
        sleep(2)


if __name__ == "__main__":
    main()
