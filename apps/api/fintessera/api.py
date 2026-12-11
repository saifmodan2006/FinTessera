from contextlib import asynccontextmanager
from datetime import date
import os
from typing import Annotated, Literal
from uuid import UUID

from fastapi import Depends, FastAPI, Query, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import Field, ValidationError
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from . import (
    access, accounting_cases, agents, assistant, bank_feed, bank_reconciliation, cash_flow, credits, drive_collection, evidence_graph, exceptions, fx, gst, intake, invitations, ledger, procurement,
    fixed_assets, foreign_bank, inventory, migration_verify, oidc, organizations, planning, scheduler, settlements, shopify_orders, statements, subledger, workbook_reports, workflows,
)
from . import firm_tasks
from . import statutory
from . import reviewed_skills
from .connectors import capabilities
from .db import database, migrate
from .demo import seed
from .documents import MAX_DOCUMENT, bank_rows, import_csv, import_xlsx, invoice_draft, invoice_workbook, match
from .models import Event, Identity, Journal, Run, Workspace
from .posting_recovery import assess as assess_posting
from .spreadsheet import MEDIA as WORKBOOK_MEDIA, STATEMENT_WORKBOOK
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


def create_app(url=None, *, demo=False, legacy_credentials=True, oidc_provider=None):
    engine, sessions = database(url)
    provider = oidc_provider or oidc.Provider.from_environment()

    @asynccontextmanager
    async def lifespan(_):
        migrate(engine)
        if demo:
            with sessions.begin() as db:
                seed(db)
        yield
        engine.dispose()

    app = FastAPI(title="FinTessera", version="0.10.0", lifespan=lifespan)
    bearer = HTTPBearer(auto_error=False)
    throttle = access.LoginThrottle()

    def session():
        with sessions.begin() as db:
            yield db

    Db = Annotated[Session, Depends(session, scope="function")]

    def identity(db: Db, request: Request, credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)]):
        actor = ledger.authenticate(db, credentials.credentials if credentials else "",
                                   demo=demo, legacy=legacy_credentials)
        companies = request.headers.getlist("x-fintessera-company")
        if companies:
            if len(companies) != 1:
                raise ledger.LedgerError("Select one company per request", 422)
            return organizations.select_company(db, actor, companies[0], request.method)
        if isinstance(actor, access.Principal) and actor.scope == "journal:draft" and request.method != "GET":
            raise ledger.LedgerError("Use the controlled MCP proposal tool with this credential", 403)
        return actor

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
        large_files = ("/documents/reviews", "/documents/invoice-workbook", "/invoices/reconcile-statement-workbook")
        limit = intake.MAX_UPLOAD if request.url.path in large_files else MAX_DOCUMENT
        length = request.headers.get("content-length")
        if length is not None and (not length.isascii() or not length.isdigit()
                                   or len(length) > 8 or int(length) > limit):
            return JSONResponse({"detail": f"Request exceeds {limit // 1024} KiB"}, status_code=413)
        if request.method in ("POST", "PUT") and length is None and request.url.path not in ("/health",):
            return JSONResponse({"detail": "Content-Length is required"}, status_code=411)
        response = await call_next(request)
        response.headers["Cache-Control"] = "no-store"
        response.headers["X-Content-Type-Options"] = "nosniff"
        return response

    @app.get("/health")
    def health(db: Db):
        db.execute(select(1))
        return {"status": "ok"}

    @app.post("/auth/login")
    def login(data: access.Login, db: Db, request: Request):
        peer = request.client.host if request.client else "unknown"
        return access.login(db, data, throttle, peer)

    @app.post("/auth/accept-invitation")
    def accept_invitation(data: invitations.Acceptance, db: Db, request: Request):
        peer = request.client.host if request.client else "unknown"
        return invitations.accept(db, data, throttle, peer)

    @app.get("/auth/oidc/available")
    def oidc_available():
        return {"available": provider is not None}

    @app.post("/auth/oidc/start")
    def oidc_start(db: Db, request: Request):
        if provider is None:
            raise ledger.LedgerError("Identity provider sign-in is disabled", 404)
        peer = request.client.host if request.client else "unknown"
        throttle.take(peer, "oidc", "start")
        return oidc.begin(db, provider)

    @app.post("/auth/oidc/complete")
    def oidc_complete(data: oidc.Callback, db: Db, request: Request):
        if provider is None:
            raise ledger.LedgerError("Identity provider sign-in is disabled", 404)
        peer = request.client.host if request.client else "unknown"
        throttle.take(peer, "oidc", ledger.token_hash(data.state.get_secret_value()))
        return oidc.complete(db, provider, data)

    @app.post("/auth/logout")
    def logout(db: Db, actor: Actor):
        if not isinstance(actor, access.Principal):
            raise ledger.LedgerError("A browser session is required", 403)
        access.revoke(db, actor)
        return {"signed_out": True}

    @app.get("/workspace")
    def workspace(db: Db, actor: Actor):
        ws = db.get(Workspace, actor.tenant)
        return {"id": ws.id, "name": ws.name, "currency": ws.currency,
                "synthetic": ws.synthetic, "user": actor.name, "role": actor.role,
                **({"member_role": actor.member_role} if isinstance(actor, access.Principal) else {}),
                **({"portfolio_view": True} if isinstance(actor, access.Principal) and actor.kind == "portfolio" else {})}

    @app.get("/statutory/rules")
    def statutory_rules(actor: Actor):
        return [rule.describe() for rule in statutory.RULES]

    @app.post("/statutory/evaluate")
    def evaluate_statutory_rule(data: statutory.Evaluation, db: Db, actor: Actor):
        return statutory.evaluate(db, actor, data)

    @app.get("/workspace/portfolio")
    def portfolio(db: Db, actor: Actor):
        return organizations.portfolio(db, actor)

    @app.get("/workspace/portfolio/tasks")
    def portfolio_tasks(as_of: PostingDate, db: Db, actor: Actor):
        return firm_tasks.summary(db, actor, as_of)

    @app.get("/workspace/organization")
    def organization_directory(db: Db, actor: Actor):
        return organizations.directory(db, actor)

    @app.post("/workspace/organization/company-grants")
    def administer_company_grant(data: organizations.CompanyGrant, db: Db, actor: Actor):
        return organizations.change_read_grant(db, data.home, data.username, data.company,
                                               enable=data.enabled, actor=actor)

    @app.get("/accounts")
    def accounts(db: Db, actor: Actor):
        return [{"code": item.code, "name": item.name, "kind": item.kind}
                for item in ledger.chart(db, actor.tenant)]

    @app.get("/reports")
    def reports(db: Db, actor: Actor, through: date | None = None):
        return ledger.report(db, actor.tenant, through)

    @app.get("/assets")
    def assets(db: Db, actor: Actor, through: date):
        return fixed_assets.report(db, actor.tenant, through)

    @app.get("/assets/categories")
    def asset_categories(db: Db, actor: Actor):
        return fixed_assets.categories(db, actor.tenant)

    @app.post("/assets/categories", status_code=201)
    def create_asset_category(data: fixed_assets.CategoryInput, db: Db, actor: Actor):
        return fixed_assets.save_category(db, actor, data)

    @app.post("/assets", status_code=201)
    def register_asset(data: fixed_assets.AssetInput, db: Db, actor: Actor):
        return fixed_assets.register(db, actor, data)

    @app.get("/assets/{asset_id}/schedule")
    def asset_schedule(asset_id: UUID, through: date, db: Db, actor: Actor):
        return fixed_assets.asset_schedule(db, actor.tenant, str(asset_id), through)

    @app.post("/assets/{asset_id}/transfers", status_code=201)
    def transfer_asset(asset_id: UUID, data: fixed_assets.TransferInput, db: Db, actor: Actor):
        return fixed_assets.transfer(db, actor, str(asset_id), data)

    @app.post("/assets/{asset_id}/drafts", status_code=201)
    def prepare_asset(asset_id: UUID, data: fixed_assets.Booking, db: Db, actor: Actor):
        return run_info(fixed_assets.prepare(db, actor, str(asset_id), data))

    @app.get("/inventory/catalog")
    def inventory_catalog(db: Db, actor: Actor):
        return inventory.catalog(db, actor.tenant)

    @app.post("/inventory/products", status_code=201)
    def create_product(data: inventory.ProductInput, db: Db, actor: Actor):
        return inventory.save_product(db, actor, data)

    @app.post("/inventory/warehouses", status_code=201)
    def create_warehouse(data: inventory.WarehouseInput, db: Db, actor: Actor):
        return inventory.save_warehouse(db, actor, data)

    @app.get("/inventory")
    def inventory_report(db: Db, actor: Actor, through: date, sku: inventory.Code | None = None):
        return inventory.report(db, actor.tenant, through, sku)

    @app.post("/inventory/products/{sku}/drafts", status_code=201)
    def prepare_stock_movement(sku: inventory.Code, data: inventory.Movement, db: Db, actor: Actor):
        return run_info(inventory.prepare(db, actor, sku, data))

    @app.post("/inventory/products/{sku}/transfers", status_code=201)
    def transfer_stock(sku: inventory.Code, data: inventory.TransferInput, db: Db, actor: Actor):
        return inventory.transfer(db, actor, sku, data)

    @app.get("/reports/evidence")
    def report_evidence(db: Db, actor: Actor, through: date | None = None):
        return evidence_graph.report_sources(db, actor.tenant, through)

    @app.get("/reports/cash-flow/policies")
    def cash_flow_policies(db: Db, actor: Actor):
        return cash_flow.history(db, actor.tenant)

    @app.put("/reports/cash-flow/policies", status_code=201)
    def save_cash_flow_policy(data: cash_flow.SavePolicy, db: Db, actor: Actor):
        return cash_flow.save(db, actor, data)

    @app.get("/reports/cash-flow")
    def cash_flow_report(db: Db, actor: Actor, start: date, end: date,
                         policy_version: Annotated[int, Query(ge=1)] | None = None):
        return cash_flow.statement(db, actor.tenant, start, end, policy_version)

    @app.post("/migration/verify")
    def verify_migration(data: migration_verify.Comparison, actor: Actor):
        return migration_verify.compare(data)

    @app.get("/reports/aging.csv")
    def aging_csv(db: Db, actor: Actor, direction: subledger.InvoiceDirection, as_of: date):
        return workbook_reports.aging(db, actor.tenant, direction, as_of)

    @app.get("/reports/journals.csv")
    def journals_csv(db: Db, actor: Actor, start: date, end: date):
        if start > end:
            raise ledger.LedgerError("Select an end date on or after the start date")
        return workbook_reports.journals(db, actor.tenant, start, end)

    @app.get("/reports/exceptions.csv")
    def exceptions_csv(db: Db, actor: Actor):
        return workbook_reports.exception_report(db, actor.tenant)

    @app.get("/overview")
    def overview(db: Db, actor: Actor):
        totals = ledger.report(db, actor.tenant)
        balances = {account["code"]: account["balance"] for account in totals["accounts"]}
        pending = db.scalar(select(func.count()).select_from(Run).where(
            Run.tenant == actor.tenant, Run.status.in_(("pending", "approved"))))
        unmatched = db.scalar(select(func.count()).select_from(bank_reconciliation.available_bank(actor.tenant).subquery()))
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

    @app.get("/runs/{run_id}/recovery")
    def recover_run(run_id: UUID, db: Db, actor: Actor):
        return assess_posting(db, actor.tenant, str(run_id))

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

    @app.post("/fx/rates", status_code=201)
    def record_fx_rate(data: fx.Rate, db: Db, actor: Actor):
        return fx.record_rate(db, actor, data)

    @app.post("/fx/quote")
    def quote_exchange(data: fx.Quote, db: Db, actor: Actor):
        return fx.convert(db, actor.tenant, data)

    @app.post("/fx/invoices", status_code=201)
    def prepare_foreign_invoice(data: fx.ForeignInvoice, db: Db, actor: Actor):
        return run_info(fx.invoice(db, actor, data))

    @app.post("/fx/settlements", status_code=201)
    def prepare_foreign_settlement(data: fx.Settlement, db: Db, actor: Actor):
        return run_info(fx.draft_settlement(db, actor, data))

    @app.get("/invoices")
    def invoices(db: Db, actor: Actor, through: date | None = None):
        return subledger.invoice_balances(db, actor.tenant, through)

    @app.get("/invoices/aging")
    def invoice_aging(db: Db, actor: Actor, direction: subledger.InvoiceDirection,
                      as_of: date) -> subledger.AgingReport:
        return subledger.aging(db, actor.tenant, direction, as_of)

    @app.post("/invoices/reconcile-statement")
    def reconcile_statement(data: statements.Statement, db: Db, actor: Actor) -> statements.StatementReport:
        return statements.reconcile(db, actor.tenant, data)

    @app.post("/skills/external/vendor-statement-reconciliation/check")
    def run_vendor_statement_skill(data: statements.Statement, db: Db, actor: Actor):
        return reviewed_skills.run_vendor_check(db, actor.tenant, data)

    @app.post("/payments", status_code=201)
    def prepare_payment(data: subledger.Payment, db: Db, actor: Actor):
        return run_info(subledger.draft_payment(db, actor, data))

    @app.get("/credits")
    def list_credits(db: Db, actor: Actor, through: date | None = None,
                     direction: subledger.InvoiceDirection | None = None) -> list[credits.CreditBalance]:
        return credits.balances(db, actor.tenant, through or date.max, direction)

    @app.post("/credits/advances", status_code=201)
    def prepare_advance(data: credits.Advance, db: Db, actor: Actor):
        return run_info(credits.draft_source(db, actor, data))

    @app.post("/credits/notes", status_code=201)
    def prepare_credit_note(data: credits.CreditNote, db: Db, actor: Actor):
        return run_info(credits.draft_source(db, actor, data))

    @app.post("/credits/{credit_id}/apply", status_code=201)
    def prepare_credit_application(credit_id: UUID, data: credits.Application, db: Db, actor: Actor):
        return run_info(credits.draft_use(db, actor, str(credit_id), data))

    @app.post("/credits/{credit_id}/refund", status_code=201)
    def prepare_advance_refund(credit_id: UUID, data: credits.CreditUse, db: Db, actor: Actor):
        return run_info(credits.draft_use(db, actor, str(credit_id), data))

    @app.get("/journals")
    def journals(db: Db, actor: Actor):
        ids = db.scalars(select(Journal.id).where(Journal.tenant == actor.tenant)
                         .order_by(Journal.booked.desc(), Journal.id).limit(100)).all()
        return [ledger.readback(db, actor.tenant, entry) for entry in ids]

    @app.get("/journals/{journal_id}/evidence-graph")
    def journal_evidence(journal_id: UUID, db: Db, actor: Actor):
        return evidence_graph.trace(db, actor.tenant, str(journal_id))

    @app.get("/journals/{journal_id}/verification")
    def verify(journal_id: UUID, db: Db, actor: Actor):
        return ledger.verification(db, actor.tenant, str(journal_id))

    @app.post("/journals/{journal_id}/reverse", status_code=201)
    def reverse(journal_id: UUID, data: Reversal, db: Db, actor: Actor):
        return run_info(ledger.reverse(db, actor, str(journal_id), data.booked))

    async def read_file(request: Request, limit):
        content = bytearray()
        async for chunk in request.stream():
            if len(content) + len(chunk) > limit:
                raise ledger.LedgerError(f"File exceeds {limit // 1024} KiB", 413)
            content.extend(chunk)
        return bytes(content), request.headers.get("content-type", "").split(";")[0]

    async def file_body(request: Request):
        return await read_file(request, MAX_DOCUMENT)

    async def document_body(request: Request):
        return await read_file(request, intake.MAX_UPLOAD)

    @app.post("/invoices/reconcile-statement-workbook")
    def reconcile_statement_workbook(data: Annotated[tuple, Depends(document_body)], db: Db, actor: Actor,
                                     direction: subledger.InvoiceDirection, party: Reference, as_of: date):
        content, media = data
        if media != WORKBOOK_MEDIA:
            raise ledger.LedgerError("Use an XLSX statement workbook", 415)
        parsed = intake.run_worker(content, STATEMENT_WORKBOOK)["accounting_rows"]
        try:
            statement = statements.Statement(direction=direction, party=party, as_of=as_of, currency="INR",
                                             lines=[entry["fields"] for entry in parsed])
        except ValidationError as exc:
            raise ledger.LedgerError("Provide unique invoice references and exact INR paise in the statement workbook") from exc
        return statements.reconcile(db, actor.tenant, statement)

    @app.get("/documents/drive/picker")
    def drive_picker(actor: Actor):
        ledger.require(actor, "preparer")
        return drive_collection.picker_config()

    @app.get("/documents/drive/imports")
    def drive_imports(db: Db, actor: Actor):
        return drive_collection.history(db, actor.tenant)

    @app.post("/documents/drive/imports", status_code=201)
    def import_drive_document(data: drive_collection.PickedFile, db: Db, actor: Actor):
        return drive_collection.collect(db, actor, data)

    @app.post("/documents/invoice-workbook", status_code=201)
    def upload_invoice_workbook(data: Annotated[tuple, Depends(document_body)], db: Db, actor: Actor):
        content, media = data
        if media != WORKBOOK_MEDIA:
            raise ledger.LedgerError("Use an XLSX invoice workbook", 415)
        return [run_info(run) for run in invoice_workbook(db, actor, content)]

    @app.post("/documents/reviews", status_code=201)
    def extract_document(actor: Actor, db: Db, data: Annotated[tuple, Depends(document_body)]):
        return intake.receive(db, actor, *data)

    @app.get("/documents/reviews")
    def document_reviews(db: Db, actor: Actor):
        rows = db.scalars(select(intake.DocumentReview).where(intake.DocumentReview.tenant == actor.tenant)
                          .order_by(intake.DocumentReview.created.desc(), intake.DocumentReview.id).limit(50))
        return [{"id": row.id, "sha256": row.sha256, "media": row.media,
                 "created": row.created, "run_id": row.prepared_run} for row in rows]

    @app.get("/documents/reviews/by-fingerprint")
    def document_by_fingerprint(sha256: Annotated[str, Query(pattern=r"^[a-f0-9]{64}$")], db: Db, actor: Actor):
        row = db.scalar(select(intake.DocumentReview).where(
            intake.DocumentReview.tenant == actor.tenant, intake.DocumentReview.sha256 == sha256))
        if row is None:
            raise ledger.LedgerError("Document review not found", 404)
        return {"id": row.id, "sha256": row.sha256}

    @app.get("/documents/reviews/{review_id}")
    def document_review(review_id: UUID, db: Db, actor: Actor):
        return intake.review_info(intake.get_review(db, actor.tenant, str(review_id)))

    @app.post("/documents/reviews/{review_id}/prepare", status_code=201)
    def prepare_document(review_id: UUID, data: Invoice, db: Db, actor: Actor):
        # Validate the amount even when the reviewed source has already produced a draft.
        try:
            data.as_proposal()
        except ValueError as exc:
            raise ledger.LedgerError("Invoice total must be positive and within the transaction limit") from exc
        return run_info(intake.to_draft(db, actor, str(review_id), data))

    @app.post("/documents/invoice", status_code=201,
              openapi_extra={"requestBody": {"required": True, "content": {
                  "application/json": {"schema": Invoice.model_json_schema()},
                  "application/pdf": {"schema": {"type": "string", "format": "binary"}}}}})
    def upload(data: Annotated[tuple, Depends(file_body)], db: Db, actor: Actor):
        return run_info(invoice_draft(db, actor, *data))

    @app.post("/bank/import", status_code=201)
    def bank_import(data: Annotated[tuple, Depends(file_body)], db: Db, actor: Actor):
        content, media = data
        if media in ("application/x-ofx", "application/ofx"):
            return bank_feed.import_ofx(db, actor, content)
        if media == WORKBOOK_MEDIA:
            return import_xlsx(db, actor, content, media)
        if media != "text/csv":
            raise ledger.LedgerError("Use a CSV, XLSX or OFX 2.x bank statement", 415)
        return import_csv(db, actor, content)

    @app.get("/bank")
    def bank(db: Db, actor: Actor):
        return bank_rows(db, actor.tenant)

    @app.get("/bank/reconciliation-proposals")
    def reconciliation_proposals(reference: Reference, db: Db, actor: Actor,
                                 tolerance_minor: Annotated[int, Query(ge=0, le=bank_reconciliation.MAX_TOLERANCE)] = 0,
                                 date_window_days: Annotated[int, Query(ge=0, le=bank_reconciliation.MAX_DATE_WINDOW)] = bank_reconciliation.DATE_WINDOW,
                                 allow_mixed_sign: bool = False):
        return bank_reconciliation.proposals(db, actor.tenant, reference, tolerance_minor, date_window_days, allow_mixed_sign)

    @app.post("/bank/match-batches", status_code=201)
    def confirm_bank_batch(data: bank_reconciliation.MatchSelection, db: Db, actor: Actor):
        return bank_reconciliation.confirm(db, actor, data)

    @app.post("/settlements/stripe/review")
    def review_stripe_payout(data: settlements.StripeReport, db: Db, actor: Actor):
        return settlements.review(db, actor.tenant, data)

    @app.post("/commerce/shopify/review")
    def review_shopify_orders(data: shopify_orders.OrderExport, db: Db, actor: Actor):
        return shopify_orders.review(db, actor.tenant, data)

    @app.get("/settlements/stripe/{payout_id}")
    def read_stripe_payout(payout_id: settlements.StripePayoutID, db: Db, actor: Actor):
        return settlements.payout_batch(db, actor.tenant, payout_id)

    @app.post("/settlements/stripe/reconcile", status_code=201)
    def reconcile_stripe_payout(data: settlements.StripeMatch, db: Db, actor: Actor):
        return settlements.reconcile(db, actor, data)

    @app.get("/bank/foreign")
    def read_foreign_bank(start: date, end: date, db: Db, actor: Actor):
        return foreign_bank.review(db, actor.tenant, start, end)

    @app.post("/bank/foreign/import", status_code=201)
    def import_foreign_bank(data: foreign_bank.Statement, db: Db, actor: Actor):
        return foreign_bank.import_statement(db, actor, data)

    @app.post("/bank/foreign/journal-drafts", status_code=201)
    def prepare_foreign_bank_leg(data: foreign_bank.Leg, db: Db, actor: Actor):
        return run_info(foreign_bank.prepare_leg(db, actor, data))

    @app.post("/bank/foreign/match-preview")
    def inspect_foreign_bank(data: bank_reconciliation.MatchSelection, db: Db, actor: Actor):
        return bank_reconciliation.inspect_selection(db, actor.tenant, data, foreign=True)

    @app.post("/bank/foreign/match-batches", status_code=201)
    def match_foreign_bank(data: bank_reconciliation.MatchSelection, db: Db, actor: Actor):
        return bank_reconciliation.confirm(db, actor, data, foreign=True)

    @app.get("/bank/match-batches/{identifier}")
    def read_bank_batch(identifier: UUID, db: Db, actor: Actor):
        return bank_reconciliation.read_batch(db, actor.tenant, str(identifier))

    @app.post("/bank/match-batches/{identifier}/release")
    def release_bank_batch(identifier: UUID, data: bank_reconciliation.ReleaseMatch, db: Db, actor: Actor):
        return bank_reconciliation.release(db, actor, str(identifier), data.reason)

    @app.post("/bank/{reference}/match")
    def match_bank(reference: Reference, data: Match, db: Db, actor: Actor):
        return match(db, actor, reference, str(data.journal_id))

    @app.post("/bank/{reference}/group-match")
    def match_group(reference: Reference, data: bank_feed.GroupSelection, db: Db, actor: Actor):
        return bank_feed.confirm_group(db, actor, reference, data)

    @app.post("/bank/release-match")
    def release_bank_match(reference: Reference, data: bank_reconciliation.ReleaseMatch, db: Db, actor: Actor):
        return bank_feed.release_legacy(db, actor, reference, data.reason)

    @app.post("/gst/compare")
    def gst_compare(data: gst.Reconciliation, actor: Actor):
        return gst.compare(data)

    @app.post("/procurement/three-way-match")
    def procurement_match(data: procurement.PurchaseMatch, actor: Actor):
        return procurement.compare(data)

    @app.get("/agents")
    def agents_list(actor: Actor):
        return agents.catalog()

    @app.post("/agents/{name}")
    def agent_run(name: str, db: Db, actor: Actor):
        return agents.run(db, actor, name)

    @app.get("/assistant/providers")
    def assistant_providers(db: Db, actor: Actor):
        return assistant.catalog(db, actor)

    @app.get("/assistant/runs")
    def assistant_history(db: Db, actor: Actor):
        return assistant.history(db, actor)

    @app.post("/assistant/runs", status_code=201)
    def assistant_plan(task: assistant.Task, db: Db, actor: Actor):
        return assistant.create(db, actor, task)

    @app.get("/assistant/runs/{run_id}")
    def assistant_get(run_id: UUID, db: Db, actor: Actor):
        return assistant.view(assistant.find(db, actor, run_id))

    @app.post("/assistant/runs/{run_id}/execute")
    def assistant_execute(run_id: UUID, db: Db, actor: Actor):
        return assistant.execute(db, actor, run_id)

    @app.get("/connectors")
    def connectors(actor: Actor):
        return capabilities()

    Slug = Annotated[str, Field(pattern=r"^[a-z0-9][a-z0-9-]{0,59}$")]

    @app.get("/workflows/templates")
    def workflow_templates(actor: Actor):
        return workflows.TEMPLATES

    @app.get("/planning/budgets")
    def budget_versions(db: Db, actor: Actor):
        return planning.budgets(db, actor.tenant)

    @app.put("/planning/budgets/{slug}", status_code=201)
    def save_budget(slug: Slug, data: planning.SaveBudget, db: Db, actor: Actor):
        return planning.save(db, actor, slug, data)

    @app.get("/planning/budgets/{slug}/{version}/variance")
    def budget_variance(slug: Slug, version: Annotated[int, Field(ge=1)], db: Db, actor: Actor,
                        month: Annotated[int, Query(ge=1, le=12)] | None = None):
        return planning.variance(db, actor.tenant, slug, version, month)

    @app.get("/planning/cash-forecast")
    def cash_forecast(data: Annotated[planning.Forecast, Query()], db: Db, actor: Actor):
        return planning.forecast(db, actor.tenant, data)

    @app.get("/workflows")
    def workflow_versions(db: Db, actor: Actor):
        return workflows.versions(db, actor.tenant)

    @app.get("/workflows/{slug}/{version}/export")
    def export_workflow(slug: Slug, version: Annotated[int, Field(ge=1)], db: Db, actor: Actor):
        return workflows.export_definition(db, actor.tenant, slug, version)

    @app.post("/workflows/{slug}/import", status_code=201)
    def import_workflow(slug: Slug, data: workflows.ImportWorkflow, db: Db, actor: Actor):
        return workflows.import_definition(db, actor, slug, data)

    @app.put("/workflows/{slug}", status_code=201)
    def save_workflow(slug: Slug, data: workflows.SaveWorkflow, db: Db, actor: Actor):
        return workflows.save(db, actor, slug, data)

    @app.post("/workflows/{slug}/{version}/start", status_code=201)
    def start_workflow(slug: Slug, version: int, db: Db, actor: Actor):
        return workflows.start(db, actor, slug, version)

    @app.get("/workflow-schedules")
    def list_schedules(db: Db, actor: Actor):
        return scheduler.list_schedules(db, actor.tenant)

    @app.post("/workflows/{slug}/{version}/schedule", status_code=201)
    def schedule_workflow(slug: Slug, version: int, data: scheduler.Scheduling, db: Db, actor: Actor):
        return scheduler.register(db, actor, slug, version, data)

    @app.post("/workflow-schedules/{schedule_id}/disable")
    def stop_schedule(schedule_id: UUID, db: Db, actor: Actor):
        return scheduler.set_enabled(db, actor, str(schedule_id), enabled=False)

    @app.post("/workflow-schedules/{schedule_id}/resume")
    def resume_schedule(schedule_id: UUID, db: Db, actor: Actor):
        return scheduler.set_enabled(db, actor, str(schedule_id), enabled=True)

    @app.get("/workflow-runs")
    def workflow_runs(db: Db, actor: Actor):
        return workflows.runs(db, actor.tenant)

    @app.get("/workflow-runs/{run_id}")
    def read_workflow_run(run_id: UUID, db: Db, actor: Actor):
        return workflows.info(workflows.get_run(db, actor.tenant, str(run_id)))

    @app.get("/workflow-runs/{run_id}/close-package")
    def read_close_package(run_id: UUID, db: Db, actor: Actor):
        run = workflows.get_run(db, actor.tenant, str(run_id))
        return workflows.close_package(db, actor.tenant, run)

    @app.post("/workflow-runs/{run_id}/close-adjustment", status_code=201)
    def prepare_close_adjustment(run_id: UUID, reference: Reference, db: Db, actor: Actor):
        draft = workflows.prepare_close_adjustment(db, actor, str(run_id), reference)
        return run_info(draft)

    @app.post("/workflow-runs/{run_id}/advance")
    def advance_workflow(run_id: UUID, data: workflows.Step, db: Db, actor: Actor):
        return workflows.advance(db, actor, str(run_id), data.checkpoint)

    @app.post("/workflow-runs/{run_id}/cancel")
    def cancel_workflow(run_id: UUID, db: Db, actor: Actor):
        return workflows.cancel(db, actor, str(run_id))

    @app.get("/exceptions")
    def exceptions_inbox(db: Db, actor: Actor):
        return exceptions.inbox(db, actor.tenant)

    @app.get("/accounting-cases")
    def case_queue(db: Db, actor: Actor, state: accounting_cases.State | None = None,
                   severity: accounting_cases.Severity | None = None,
                   category: accounting_cases.Category | None = None,
                   q: Annotated[str, Query(min_length=1, max_length=100)] | None = None):
        return accounting_cases.queue(db, actor.tenant, state, severity, category, q)

    @app.get("/accounting-cases/{identifier}")
    def case_detail(identifier: UUID, db: Db, actor: Actor):
        return accounting_cases.detail(db, actor.tenant, str(identifier))

    @app.post("/accounting-cases", status_code=201)
    def create_case(data: accounting_cases.Finding, db: Db, actor: Actor):
        return accounting_cases.create(db, actor, data)

    @app.post("/accounting-cases/assign")
    def assign_cases(data: accounting_cases.Assignment, db: Db, actor: Actor):
        return accounting_cases.assign(db, actor, data)

    @app.post("/accounting-cases/{identifier}/submit")
    def submit_case(identifier: UUID, data: accounting_cases.Submit, db: Db, actor: Actor):
        return accounting_cases.submit(db, actor, str(identifier), data)

    @app.post("/accounting-cases/{identifier}/{decision}")
    def decide_case(identifier: UUID, decision: Literal["resolve", "reopen"],
                    data: accounting_cases.Decision, db: Db, actor: Actor):
        return accounting_cases.decide(db, actor, str(identifier), data, reopen=decision == "reopen")

    @app.post("/workflow-runs/{identifier}/accounting-cases")
    def capture_close_cases(identifier: UUID, db: Db, actor: Actor):
        return accounting_cases.capture_close(db, actor, str(identifier))

    @app.get("/evidence")
    def evidence(db: Db, actor: Actor):
        return [{"action": item.action, "actor": item.actor, "subject": item.subject,
                 "occurred": item.occurred, "detail": item.detail}
                for item in db.scalars(select(Event).where(Event.tenant == actor.tenant)
                .order_by(Event.revision.desc()).limit(100))]

    return app


def app_factory():
    return create_app(demo=os.environ.get("FINTESSERA_DEMO") == "1",
                      legacy_credentials=os.environ.get("FINTESSERA_DISABLE_LEGACY_CREDENTIALS") != "1")
