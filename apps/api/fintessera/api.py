from contextlib import asynccontextmanager
from datetime import date
import os
from typing import Annotated
from uuid import UUID

from fastapi import Depends, FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from . import agents, gst, ledger
from .connectors import capabilities
from .db import database, migrate
from .demo import seed
from .documents import MAX_DOCUMENT, bank_rows, import_csv, invoice_draft, match
from .models import BankRow, Event, Identity, Journal, Run, Workspace
from .schemas import Draft, Input, Invoice, PostingDate, Proposal, Reference


class Preview(Input):
    digest: Annotated[str, Field(pattern=r"^[0-9a-f]{64}$")]


class Approval(Input):
    token: Annotated[str, Field(min_length=40, max_length=100)]


class Reversal(Input):
    booked: PostingDate


class Match(Input):
    journal_id: UUID


def run_info(run):
    return {key: getattr(run, key) for key in
            ("id", "source", "evidence", "proposal", "digest", "prepared_by", "status",
             "approved_by", "expires", "created", "reversal_of")}


def create_app(url=None, *, demo=False):
    engine, sessions = database(url)

    @asynccontextmanager
    async def lifespan(_):
        migrate(engine)
        if demo:
            with sessions.begin() as db:
                seed(db)
        yield
        engine.dispose()

    app = FastAPI(title="FinTessera", version="0.1.0", lifespan=lifespan)
    bearer = HTTPBearer(auto_error=False)

    def session():
        with sessions.begin() as db:
            yield db

    Db = Annotated[Session, Depends(session, scope="function")]

    def identity(db: Db, credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)]):
        return ledger.authenticate(db, credentials.credentials if credentials else "")

    Actor = Annotated[Identity, Depends(identity)]

    @app.exception_handler(ledger.LedgerError)
    async def ledger_error(_, exc):
        return JSONResponse({"detail": str(exc)}, status_code=exc.status)

    @app.exception_handler(RequestValidationError)
    async def invalid_request(_, exc):
        return JSONResponse({"detail": "Input validation failed",
                             "fields": [{"location": e["loc"], "message": e["msg"]} for e in exc.errors()]},
                            status_code=422)

    @app.middleware("http")
    async def protect_responses(request, call_next):
        length = request.headers.get("content-length")
        if length is not None and (not length.isascii() or not length.isdigit()
                                   or len(length) > 8 or int(length) > MAX_DOCUMENT):
            return JSONResponse({"detail": "Request exceeds 128 KiB"}, status_code=413)
        if request.method == "POST" and length is None and request.url.path not in ("/health",):
            return JSONResponse({"detail": "Content-Length is required"}, status_code=411)
        response = await call_next(request)
        response.headers["Cache-Control"] = "no-store"
        response.headers["X-Content-Type-Options"] = "nosniff"
        return response

    @app.get("/health")
    def health(db: Db):
        db.execute(select(1))
        return {"status": "ok"}

    @app.get("/workspace")
    def workspace(db: Db, actor: Actor):
        ws = db.get(Workspace, actor.tenant)
        return {"id": ws.id, "name": ws.name, "currency": ws.currency,
                "synthetic": ws.synthetic, "user": actor.name, "role": actor.role}

    @app.get("/accounts")
    def accounts(db: Db, actor: Actor):
        return [{"code": item.code, "name": item.name, "kind": item.kind}
                for item in ledger.chart(db, actor.tenant)]

    @app.get("/reports")
    def reports(db: Db, actor: Actor, through: date | None = None):
        return ledger.report(db, actor.tenant, through)

    @app.get("/overview")
    def overview(db: Db, actor: Actor):
        totals = ledger.report(db, actor.tenant)
        balances = {account["code"]: account["balance"] for account in totals["accounts"]}
        pending = db.scalar(select(func.count()).select_from(Run).where(
            Run.tenant == actor.tenant, Run.status.in_(("pending", "approved"))))
        unmatched = db.scalar(select(func.count()).select_from(BankRow).where(
            BankRow.tenant == actor.tenant, BankRow.matched_journal.is_(None)))
        return {"cash": balances.get("1000", 0), "receivables": balances.get("1100", 0),
                "payables": balances.get("2000", 0), "revenue": totals["revenue"],
                "expenses": totals["expense"], "pending": pending, "unmatched": unmatched}

    @app.post("/simulate")
    def simulate(data: Proposal, db: Db, actor: Actor):
        return ledger.simulate(db, actor.tenant, data)

    @app.post("/runs", status_code=201)
    def prepare(data: Draft, db: Db, actor: Actor):
        return run_info(ledger.prepare(db, actor, f"manual:{data.reference.casefold()}",
                                       data.proposal, {"kind": "manual", "reference": data.reference}))

    @app.get("/runs")
    def runs(db: Db, actor: Actor):
        return [run_info(run) for run in db.scalars(select(Run).where(Run.tenant == actor.tenant)
                .order_by(Run.created.desc(), Run.id).limit(100))]

    @app.get("/runs/{run_id}")
    def run_detail(run_id: UUID, db: Db, actor: Actor):
        run = ledger.get_run(db, actor.tenant, str(run_id))
        journal = db.scalar(select(Journal.id).where(Journal.tenant == actor.tenant, Journal.run_id == run.id))
        return {**run_info(run), "journal_id": journal}

    @app.post("/runs/{run_id}/approve")
    def approve(run_id: UUID, data: Preview, db: Db, actor: Actor):
        token, expires = ledger.approve(db, actor, str(run_id), data.digest)
        return {"token": token, "expires": expires}

    @app.post("/runs/{run_id}/execute")
    def execute(run_id: UUID, data: Approval, db: Db, actor: Actor):
        return ledger.execute(db, actor, str(run_id), data.token)

    @app.post("/runs/{run_id}/cancel")
    def cancel(run_id: UUID, db: Db, actor: Actor):
        return run_info(ledger.cancel(db, actor, str(run_id)))

    @app.get("/journals")
    def journals(db: Db, actor: Actor):
        ids = db.scalars(select(Journal.id).where(Journal.tenant == actor.tenant)
                         .order_by(Journal.booked.desc(), Journal.id).limit(100)).all()
        return [ledger.readback(db, actor.tenant, entry) for entry in ids]

    @app.get("/journals/{journal_id}/verification")
    def verify(journal_id: UUID, db: Db, actor: Actor):
        return ledger.verification(db, actor.tenant, str(journal_id))

    @app.post("/journals/{journal_id}/reverse", status_code=201)
    def reverse(journal_id: UUID, data: Reversal, db: Db, actor: Actor):
        return run_info(ledger.reverse(db, actor, str(journal_id), data.booked))

    async def file_body(request: Request):
        content = bytearray()
        async for chunk in request.stream():
            if len(content) + len(chunk) > MAX_DOCUMENT:
                raise ledger.LedgerError("File exceeds 128 KiB", 413)
            content.extend(chunk)
        return bytes(content), request.headers.get("content-type", "").split(";")[0]

    @app.post("/documents/invoice", status_code=201,
              openapi_extra={"requestBody": {"required": True, "content": {
                  "application/json": {"schema": Invoice.model_json_schema()},
                  "application/pdf": {"schema": {"type": "string", "format": "binary"}}}}})
    def upload(data: Annotated[tuple, Depends(file_body)], db: Db, actor: Actor):
        return run_info(invoice_draft(db, actor, *data))

    @app.post("/bank/import", status_code=201)
    def bank_import(data: Annotated[tuple, Depends(file_body)], db: Db, actor: Actor):
        content, media = data
        if media != "text/csv":
            raise ledger.LedgerError("Use a text/csv bank statement", 415)
        return import_csv(db, actor, content)

    @app.get("/bank")
    def bank(db: Db, actor: Actor):
        return bank_rows(db, actor.tenant)

    @app.post("/bank/{reference}/match")
    def match_bank(reference: Reference, data: Match, db: Db, actor: Actor):
        return match(db, actor, reference, str(data.journal_id))

    @app.post("/gst/compare")
    def gst_compare(data: gst.Reconciliation, actor: Actor):
        return gst.compare(data)

    @app.get("/agents")
    def agents_list(actor: Actor):
        return agents.catalog()

    @app.post("/agents/{name}")
    def agent_run(name: str, db: Db, actor: Actor):
        return agents.run(db, actor, name)

    @app.get("/connectors")
    def connectors(actor: Actor):
        return capabilities()

    @app.get("/evidence")
    def evidence(db: Db, actor: Actor):
        return [{"action": item.action, "actor": item.actor, "subject": item.subject,
                 "occurred": item.occurred, "detail": item.detail}
                for item in db.scalars(select(Event).where(Event.tenant == actor.tenant)
                .order_by(Event.revision.desc()).limit(100))]

    return app


def app_factory():
    return create_app(demo=os.environ.get("FINTESSERA_DEMO") == "1")
