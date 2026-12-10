"""Run a synthetic end-to-end acceptance scenario in an isolated Compose project."""

from argparse import ArgumentParser
from concurrent.futures import ThreadPoolExecutor
from csv import DictReader
import json
import os
from pathlib import Path
import subprocess
import sys
import time
from urllib.error import HTTPError
from urllib.request import Request, urlopen
from uuid import uuid4


ROOT = Path(__file__).resolve().parents[1]
PREP = "paper-and-ink"
APPROVER = "second-pair-of-eyes"
READER = "ledger-reader"
OTHER = "another-workspace"


def request(base, path, *, token=None, payload=None, content_type="application/json", status=200, method=None):
    headers = {"Content-Type": content_type}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    if payload is not None and not isinstance(payload, bytes):
        payload = json.dumps(payload).encode()
    req = Request(f"{base}{path}", data=payload, headers=headers, method=method)
    try:
        result = urlopen(req, timeout=15)
    except HTTPError as exc:
        result = exc
    with result:
        body = result.read()
        if result.code != status:
            raise AssertionError(f"{path}: expected HTTP {status}, got {result.code}: {body[:300]!r}")
        return json.loads(body) if result.headers.get_content_type() == "application/json" else body


def wait_ready(base, attempts=30):
    for _ in range(attempts):
        try:
            if request(base, "/health")["status"] == "ok":
                return
        except (OSError, AssertionError):
            time.sleep(1)
    raise RuntimeError("API did not become healthy")


def scenario(api, web, compose):
    assert b"FinTessera" in request(web, "/workspace?demo=1")
    assert request(web, "/api/books/workspace", token=PREP)["synthetic"]
    original = request(api, "/reports", token=READER)
    assert original["debits"] == original["credits"] == 5_445_000
    content = (ROOT / "fixtures/purchase-invoice.json").read_bytes()
    route = "/documents/invoice"
    run = request(api, route, payload=content, token=PREP, status=201)
    assert run["evidence"]["fields"]["party"] == "Marigold Packaging"
    request(api, route, payload=content, token=PREP, status=409)
    statement = request(api, "/bank/import", token=PREP, status=201, content_type="text/csv",
                        payload=(ROOT / "fixtures/bank.csv").read_bytes())
    assert (statement["inserted"], statement["duplicates"]) == (1, 1)
    bank = {row["reference"]: row for row in request(api, "/bank", token=READER)}
    assert bank["bank-018"]["status"] == bank["bank-031"]["status"] == "Unmatched"
    [candidate] = bank["bank-017"]["suggestions"]
    assert request(api, "/bank/bank-017/match", token=APPROVER,
                   payload={"journal_id": candidate["journal_id"]})["status"] == "Matched"
    preview = request(api, "/simulate", token=PREP, payload=run["proposal"])
    assert preview["debits"] == preview["credits"] == 125045
    assert preview["changes"]["liability"] == 125045
    assert request(api, "/reports", token=READER) == original
    run_path = f"/runs/{run['id']}"
    request(api, run_path + "/approve", token=PREP, payload={"digest": run["digest"]}, status=403)
    approval = request(api, run_path + "/approve", token=APPROVER, payload={"digest": run["digest"]})
    compose("restart", "api")
    wait_ready(api)
    request(api, run_path + "/execute", token=APPROVER, payload={"token": "z"*43}, status=403)
    assert request(api, run_path, token=READER)["status"] == "approved"

    def execute():
        try:
            return request(api, run_path + "/execute", token=APPROVER, payload={"token": approval["token"]})
        except AssertionError as exc:
            if "got 409:" not in str(exc):
                raise
            return None

    with ThreadPoolExecutor(max_workers=2) as work:
        results = [result for result in work.map(lambda _: execute(), range(2)) if result is not None]
    [posted] = results
    journal_path = f"/journals/{posted['journal']['id']}/verification"
    evidence = request(api, journal_path, token=READER)
    assert evidence["status"] == "verified" and posted == evidence
    request(api, journal_path, token=OTHER, status=404)
    request(api, run_path, token=OTHER, status=404)
    assert request(api, "/journals", token=OTHER) == []
    totals = request(api, "/reports", token=READER)
    assert totals["debits"] == totals["credits"] == 5_570_045
    assert totals["asset"] == 4_350_000
    assert totals["liability"] == 770_045
    assert totals["profit"] == 1_079_955
    assert totals["asset"] == totals["equity"] + totals["liability"] + totals["profit"]
    return {"synthetic": True, "status": "passed", "currency": "INR", "amount_unit": "paise",
            "bank": statement, "verification": evidence, "reports": totals,
            "controls": ["duplicate source", "tenant isolation", "approval identity", "forged token rejection",
                         "two simultaneous posting requests", "restart after approval", "independent readback"]}


def expanded_scenario(api, compose):
    source = (ROOT / "fixtures/invoice-layout.pdf").read_bytes()
    review = request(api, "/documents/reviews", token=PREP, payload=source,
                     content_type="application/pdf", status=201)
    assert review["fields"]["total"]["value"] == "236.00"
    assert review["fields"]["number"]["sources"][0]["method"] == "pdf-text"
    review_path = f"/documents/reviews/{review['id']}"
    request(api, review_path, token=OTHER, status=404)
    draft = request(api, review_path + "/prepare", token=PREP, status=201,
                    payload={"direction": "purchase", "party": "Copper Finch Studio", "number": "REV-0000000000000",
                             "booked": "2026-07-08", "due": "2026-07-10", "currency": "INR", "total": "236.00"})

    def post(run):
        path = f"/runs/{run['id']}"
        approved = request(api, path + "/approve", token=APPROVER, payload={"digest": run["digest"]})
        return request(api, path + "/execute", token=APPROVER, payload={"token": approved["token"]})["journal"]

    invoice = post(draft)
    payment = request(api, "/payments", token=PREP, status=201,
                      payload={"invoice_id": draft["id"], "reference": "GOLD-PAY", "booked": "2026-07-12", "amount": 1200})
    payment_journal = post(payment)
    balances = request(api, "/invoices", token=READER)
    balance = next(row for row in balances if row["id"] == draft["id"])
    assert (balance["paid"], balance["remaining"]) == (1200, 22400)
    aging = request(api, "/invoices/aging?direction=purchase&as_of=2026-07-12", token=READER)
    supplier = next(row for row in aging["parties"] if row["party"] == "Copper Finch Studio")
    assert supplier["overdue_1_30"] == 22400
    graph = request(api, f"/journals/{payment_journal['id']}/evidence-graph", token=READER)
    assert any(edge["relation"] == "allocated_to" and edge["to"] == draft["id"] for edge in graph["edges"])
    ofx = (ROOT / "fixtures/bank-inr.ofx").read_bytes()
    assert request(api, "/bank/import", token=PREP, content_type="application/x-ofx", payload=ofx,
                   status=201)["inserted"] == 1
    payload = {"expected_version": 0, "definition": {"title": "Live close packet", "nodes": [
        {"kind": "trial_balance"}, {"kind": "human_review"}, {"kind": "bank_review"}]}}
    response = request(api, "/workflows/gold-close", token=PREP, payload=payload, method="PUT", status=201)
    assert response["version"] == 1
    flow = request(api, "/workflows/gold-close/1/start", token=PREP, payload=b"", status=201)
    base = f"/workflow-runs/{flow['id']}"
    assert request(api, base + "/advance", token=PREP, payload={"checkpoint": 0})["status"] == "awaiting_review"
    compose("restart", "api")
    wait_ready(api)
    request(api, base + "/advance", token=PREP, payload={"checkpoint": 1}, status=403)
    request(api, base + "/advance", token=APPROVER, payload={"checkpoint": 1})
    checkpoint = request(api, base + "/advance", token=PREP, payload={"checkpoint": 2})
    assert checkpoint["status"] == "completed"
    return {"invoice_journal": invoice["id"], "invoice_balance": balance, "evidence_graph": graph,
            "payable_aging": aging, "workflow": checkpoint, "ofx_imported": True}


def credit_scenario(api):
    booked = "2026-07-22"

    def draft(path, **fields):
        return request(api, path, token=PREP, status=201, payload={"booked": booked, **fields})

    def approve(run):
        return request(api, f"/runs/{run['id']}/approve", token=APPROVER, payload={"digest": run["digest"]})["token"]

    def execute(run, token, status=200):
        return request(api, f"/runs/{run['id']}/execute", token=APPROVER,
                       payload={"token": token}, status=status)

    invoice = draft("/documents/invoice", direction="purchase", party="Golden Credit Supplier",
                    number="GOLD-CREDIT-INVOICE", currency="INR", total="100.00")
    execute(invoice, approve(invoice))
    advance = draft("/credits/advances", direction="purchase", party="Golden Credit Supplier",
                    reference="GOLD-ADVANCE", amount=6000)
    execute(advance, approve(advance))
    apply_path = f"/credits/{advance['id']}/apply"
    first = draft(apply_path, invoice_id=invoice["id"], reference="GOLD-USE", amount=4000)
    competing = draft(apply_path, invoice_id=invoice["id"], reference="GOLD-OVERUSE", amount=4000)
    first_token, competing_token = approve(first), approve(competing)
    application = execute(first, first_token)["journal"]
    execute(competing, competing_token, 409)
    note = draft("/credits/notes", invoice_id=invoice["id"], reference="GOLD-NOTE", amount=1000)
    execute(note, approve(note))
    note_use = draft(f"/credits/{note['id']}/apply", invoice_id=invoice["id"], reference="GOLD-NOTE-USE", amount=1000)
    execute(note_use, approve(note_use))
    open_items = request(api, f"/invoices?through={booked}", token=READER)
    remaining = next(row["remaining"] for row in open_items if row["id"] == invoice["id"])
    assert remaining == 5000
    credits = request(api, f"/credits?through={booked}&direction=purchase", token=READER)
    assert {row["id"]: row["remaining_minor"] for row in credits} == {advance["id"]: 2000, note["id"]: 0}
    check = request(api, "/agents/credit-register-review", token=READER, payload=b"")
    assert not check["result"]["escalate"]
    evidence = request(api, f"/journals/{application['id']}/evidence-graph", token=READER)
    assert {"allocated_to", "consumes_credit"} <= {edge["relation"] for edge in evidence["edges"]}
    return {"invoice_remaining_minor": remaining, "credits": credits, "overuse_rejected": True,
            "control_check": check["result"], "evidence_graph": evidence}


def reconciliation_scenario(api, compose):
    journals = []
    for label, amount in (("GOLD-BATCH-CASH-A", 4000), ("GOLD-BATCH-CASH-B", 6000)):
        run = request(api, "/runs", token=PREP, status=201, payload={"reference": label, "proposal": {
            "booked": "2026-07-25", "memo": label, "lines": [
                {"account": "1000", "debit": amount}, {"account": "4000", "credit": amount},
            ],
        }})
        path = f"/runs/{run['id']}"
        approval = request(api, path + "/approve", token=APPROVER, payload={"digest": run["digest"]})
        posted = request(api, path + "/execute", token=APPROVER, payload={"token": approval["token"]})
        journals.append(posted["journal"]["id"])
    csv = (b"reference,booked,amount,memo\n"
           b"GOLD-BATCH-A,2026-07-25,30.00,Deposit A\nGOLD-BATCH-B,2026-07-26,70.00,Deposit B\n")
    request(api, "/bank/import", token=PREP, content_type="text/csv", payload=csv, status=201)
    path = "/bank/reconciliation-proposals?reference=gold-batch-a"
    result = request(api, path, token=READER)
    assert any(row["confirmable"] and {item["journal_id"] for item in row["cash_journals"]} == set(journals)
               for row in result["proposals"])
    selection = {"bank_references": ["gold-batch-a", "gold-batch-b"], "journal_ids": journals}
    request(api, "/bank/match-batches", token=PREP, payload=selection, status=403)
    batch = request(api, "/bank/match-batches", token=APPROVER, payload=selection, status=201)
    request(api, "/bank/match-batches", token=APPROVER, payload=selection, status=409)
    compose("restart", "api")
    wait_ready(api)
    batch_path = f"/bank/match-batches/{batch['id']}"
    assert request(api, batch_path, token=READER) == batch
    assert request(api, path, token=READER)["proposals"] == []
    released = request(api, batch_path + "/release", token=APPROVER, payload={"reason": "Golden release check"})
    assert released["status"] == "released" and released["evidence"] == batch["evidence"]
    return {"evidence": batch["evidence"], "duplicate_rejected": True, "restart_verified": True, "released": True}


def customer_close_scenario(api):
    cutoff = "2026-07-31"
    before = request(api, f"/reports?through={cutoff}", token=READER)

    def prepare(path, payload):
        return request(api, path, token=PREP, payload=payload, status=201)

    def post(run):
        path = f"/runs/{run['id']}"
        approval = request(api, path + "/approve", token=APPROVER, payload={"digest": run["digest"]})
        checked = request(api, path + "/execute", token=APPROVER, payload={"token": approval["token"]})
        assert checked["status"] == "verified"
        return checked["journal"]

    customer = "Golden Journey Customer"
    invoice_fields = {"direction": "sale", "number": "GOLD-CUST-01", "booked": "2026-07-28",
                      "party": customer, "currency": "INR", "total": "200.00"}
    invoice = prepare("/documents/invoice", invoice_fields)
    sales_journal = post(invoice)
    request(api, "/documents/invoice", token=PREP, payload=invoice_fields, status=409)
    part = {"invoice_id": invoice["id"], "booked": "2026-07-29"}
    post(prepare("/payments", part | {"reference": "GOLD-CUST-RECEIPT", "amount": 7000}))
    credit = prepare("/credits/notes", part | {"reference": "GOLD-CUST-NOTE", "amount": 2500})
    credit_journal = post(credit)
    post(prepare(f"/credits/{credit['id']}/apply", part | {"reference": "GOLD-CUST-USE", "amount": 2500}))
    graph = request(api, f"/journals/{credit_journal['id']}/evidence-graph", token=READER)
    assert any(edge["relation"] == "credits_invoice" and edge["to"] == invoice["id"] for edge in graph["edges"])
    assert request(api, f"/journals/{sales_journal['id']}/verification", token=READER)["status"] == "verified"
    request(api, f"/journals/{sales_journal['id']}/verification", token=OTHER, status=404)

    statement = request(api, "/invoices/reconcile-statement", token=READER, payload={
        "direction": "sale", "party": customer, "currency": "INR", "as_of": cutoff,
        "lines": [{"invoice": "GOLD-CUST-01", "outstanding_minor": 11000},
                  {"invoice": "UNBOOKED-01", "outstanding_minor": 550}],
    })
    assert statement["books_minor"] == 10500 and statement["difference_minor"] == 1050
    assert {row["status"] for row in statement["lines"]} == {"amount_difference", "statement_only"}
    purchase = json.loads((ROOT / "examples/three-way-purchase.json").read_text(encoding="utf-8"))
    purchase["invoices"][0].update(unit_minor=130, net_minor=1300)
    discrepancy = request(api, "/procurement/three-way-match", token=READER, payload=purchase)
    assert discrepancy["status"] == "review_required"
    assert any(item["code"] == "unit_price_variance" and item["difference_minor"] == 5
               for item in discrepancy["exceptions"])
    after = request(api, f"/reports?through={cutoff}", token=READER)
    assert after["debits"] == after["credits"] == before["debits"] + 32000
    for code, expected in {"1000": 7000, "1100": 10500, "4000": 17500}.items():
        closing = next(row["balance"] for row in after["accounts"] if row["code"] == code)
        opening = next(row["balance"] for row in before["accounts"] if row["code"] == code)
        assert closing - opening == expected
    exceptions_csv = request(api, "/reports/exceptions.csv", token=READER)
    exceptions = list(DictReader(exceptions_csv.decode().splitlines()))
    assert any(item["kind"] == "bank" for item in exceptions)

    close_inputs = {
        "expected_invoices": [
            {key: invoice_fields[key] for key in ("direction", "party", "number", "booked")},
            {"direction": "sale", "party": customer, "number": "UNBOOKED-01", "booked": cutoff},
        ],
        "statements": [{"direction": "sale", "party": customer, "currency": "INR", "as_of": cutoff,
                        "lines": [{"invoice": "GOLD-CUST-01", "outstanding_minor": 11000}]}],
        "purchases": [purchase],
        "adjustments": [{"reference": "GOLD-ACCRUAL", "explanation": "Review a synthetic accrual", "proposal": {
            "booked": cutoff, "memo": "July expense accrual",
            "lines": [{"account": "5000", "debit": 1300}, {"account": "2000", "credit": 1300}],
        }}],
    }
    definition = {"title": "Golden customer close", "nodes": [
        {"kind": "month_end_packet", "period_start": "2026-07-01", "period_end": cutoff, "evidence": close_inputs},
        {"kind": "human_review"}]}
    request(api, "/workflows/golden-customer-close", token=PREP,
            payload={"definition": definition, "expected_version": 0}, method="PUT", status=201)
    run = prepare("/workflows/golden-customer-close/1/start", b"")
    path = f"/workflow-runs/{run['id']}"
    request(api, path + "/advance", token=PREP, payload={"checkpoint": 0})
    request(api, path + "/advance", token=APPROVER, payload={"checkpoint": 1})
    package = request(api, path + "/close-package", token=READER)
    assert package["packet"]["trial_balance"] == after and package["status"] == "completed"
    assert package["packet"]["journals"]["journal_count"] > 0
    checks = package["packet"]["supporting_checks"]
    assert package["packet"]["exceptions"]["missing_expected_invoices"] == 1
    assert checks["expected_invoices"][0]["journal_id"] == sales_journal["id"]
    assert checks["statements"][0]["difference_minor"] == 500
    assert checks["purchases"][0]["status"] == "review_required"
    assert checks["adjustments"][0]["simulation"]["profit_change"] == -1300
    adjustment = prepare(path + "/close-adjustment?reference=GOLD-ACCRUAL", b"")
    assert adjustment["status"] == "pending"
    assert adjustment["evidence"]["close_snapshot_sha256"] == package["packet"]["snapshot_sha256"]
    posted = post(adjustment)
    trace = request(api, f"/journals/{posted['id']}/evidence-graph", token=READER)
    assert any(edge["relation"] == "prepared_from" and edge["from"] == run["id"] for edge in trace["edges"])
    assert request(api, path + "/close-package", token=READER)["status"] == "outdated"
    adjusted = request(api, f"/reports?through={cutoff}", token=READER)
    assert adjusted["debits"] == adjusted["credits"] == after["debits"] + 1300
    return {"customer_statement": statement, "purchase_exception": discrepancy, "exception_rows": len(exceptions),
            "close_sha256": package["review"]["snapshot_sha256"], "closing_debits_minor": after["debits"],
            "close_supporting_checks": checks, "adjustment_journal": posted["id"],
            "adjusted_debits_minor": adjusted["debits"]}


def net_settlement_scenario(api):
    journals = []
    for label, lines in (
        ("GOLD-PAYOUT-GROSS", [{"account": "1000", "debit": 12500}, {"account": "4000", "credit": 12500}]),
        ("GOLD-PAYOUT-FEE", [{"account": "5000", "debit": 550}, {"account": "1000", "credit": 550}]),
    ):
        draft = request(api, "/runs", token=PREP, status=201, payload={
            "reference": label, "proposal": {"booked": "2026-08-10", "memo": label, "lines": lines}})
        path = f"/runs/{draft['id']}"
        approval = request(api, path + "/approve", token=APPROVER, payload={"digest": draft["digest"]})
        posted = request(api, path + "/execute", token=APPROVER, payload={"token": approval["token"]})
        journals.append(posted["journal"]["id"])
    request(api, "/bank/import", token=PREP, content_type="text/csv", status=201,
            payload=b"reference,booked,amount,memo\nGOLD-PAYOUT,2026-08-10,119.50,Synthetic net payout\n")
    query = "/bank/reconciliation-proposals?reference=gold-payout&date_window_days=0"
    assert request(api, query, token=READER)["proposals"] == []
    records = request(api, query + "&allow_mixed_sign=true", token=READER)["proposals"]
    assert any(item["mixed_sign"] and item["cash_net_minor"] == 11950 and item["confirmable"] for item in records)
    selection = {"bank_references": ["gold-payout"], "journal_ids": journals,
                 "date_window_days": 0, "allow_mixed_sign": True}
    batch = request(api, "/bank/match-batches", token=APPROVER, payload=selection, status=201)
    assert batch["evidence"]["bank_net_minor"] == batch["evidence"]["cash_net_minor"] == 11950
    request(api, "/bank/match-batches", token=APPROVER, payload=selection, status=409)
    return batch["evidence"]


def rehearse_database(compose):
    db = ("exec", "-T", "db")
    user = ("-U", "fintessera")
    destination = "fintessera_restore_rehearsal"
    archive = "/tmp/fintessera-rehearsal.dump"
    compose(*db, "pg_dump", *user, "-Fc", "-f", archive, "fintessera")
    compose(*db, "createdb", *user, destination)
    compose(*db, "pg_restore", *user, "--exit-on-error", "--no-owner", "-d", destination, archive)
    sql = ("SELECT count(*), coalesce(sum(debit),0), coalesce(sum(credit),0), "
           "(SELECT count(*) FROM workflow_runs), (SELECT count(*) FROM document_reviews) FROM lines")
    query = (*db, "psql", *user, "-At", "-c", sql)
    live = compose(*query, "fintessera", capture=True)
    restored = compose(*query, destination, capture=True)
    assert restored == live and len(restored.split("|")) == 5
    lines, debits, credits, workflows, reviews = map(int, restored.split("|"))
    assert lines > 0 and debits == credits > 0 and workflows > 0 and reviews > 0
    revision_query = (*db, "psql", *user, "-At", "-c", "SELECT version_num FROM alembic_version")
    revision = compose(*revision_query, "fintessera", capture=True)
    assert revision and compose(*revision_query, destination, capture=True) == revision
    return {"line_count": lines, "debits": debits, "credits": credits,
            "workflows": workflows, "document_reviews": reviews, "migration_revision": revision, "status": "matched"}


def verify_browser(api, web, compose):
    import shutil
    from preview_checks import portfolio_fixture

    npm = shutil.which("npm.cmd" if sys.platform == "win32" else "npm")
    node = shutil.which("node")
    if not npm or not node:
        raise RuntimeError("Node and npm are required for browser verification")
    env = {**os.environ, "FINTESSERA_WEB_URL": web, "FINTESSERA_SDK_SMOKE": api,
           "FINTESSERA_BROWSER_PORTFOLIO": json.dumps(portfolio_fixture(compose))}
    started = time.perf_counter()
    subprocess.run([npm, "run", "test:e2e", "--prefix", "apps/web"], cwd=ROOT, env=env, check=True)
    browser_seconds = round(time.perf_counter() - started, 2)
    subprocess.run([npm, "test", "--prefix", "packages/sdk"], cwd=ROOT, env=env, check=True)
    journals = request(api, "/journals", token=READER)
    action_env = {**env, "FINTESSERA_ORIGIN": api, "FINTESSERA_JOURNAL_ID": journals[0]["id"],
                  "FINTESSERA_TOKEN": READER}
    subprocess.run([node, str(ROOT / "extensions/github-action/verify.mjs")], cwd=ROOT, env=action_env, check=True)
    return {"playwright": "passed", "seconds": browser_seconds, "sdk": "passed", "github_action_command": "passed"}


def rehearse_upgrade(compose):
    destination = "fintessera_upgrade_rehearsal"
    compose("exec", "-T", "db", "createdb", "-U", "fintessera", destination)
    check = """
import json
from pathlib import Path
from alembic import command
from alembic.config import Config
from sqlalchemy import func, inspect, select, text
from sqlalchemy.engine import make_url
from fintessera.db import database, get_url, migrate
from fintessera import models
from fintessera.demo import seed

engine, sessions = database(make_url(get_url()).set(database="fintessera_upgrade_rehearsal"))
config = Config()
config.set_main_option("script_location", str(Path(models.__file__).parent / "migrations"))
with engine.connect() as connection:
    config.attributes["connection"] = connection
    command.upgrade(config, "0009_access_scopes")
assert not inspect(engine).has_table("assistant_runs")
with sessions.begin() as db:
    seed(db)
    original = tuple(db.execute(select(func.count(), func.sum(models.Line.debit), func.sum(models.Line.credit))).one())
migrate(engine)
with sessions.begin() as db:
    migrated = tuple(db.execute(select(func.count(), func.sum(models.Line.debit), func.sum(models.Line.credit))).one())
    revision = db.scalar(text("SELECT version_num FROM alembic_version"))
assert original == migrated and migrated[0] > 0 and migrated[1] == migrated[2]
assert inspect(engine).has_table("assistant_runs")
print(json.dumps({"from": "0009_access_scopes", "to": revision, "preserved_line_count": int(migrated[0]),
                  "preserved_debits": int(migrated[1]), "preserved_credits": int(migrated[2])}))
"""
    return json.loads(compose("exec", "-T", "api", "python", "-c", check, capture=True))


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--api-port", type=int, default=18088)
    parser.add_argument("--web-port", type=int, default=13017)
    parser.add_argument("--output", type=Path, default=ROOT / "dist" / "golden-verification.json")
    parser.add_argument("--expanded", action="store_true", help="Check the new document, payment and workflow paths")
    parser.add_argument("--preview", action="store_true", help="Check 0.3 member, isolation, FX and scheduled paths")
    parser.add_argument("--browser", action="store_true", help="Run browser and SDK checks against the isolated production build")
    args = parser.parse_args()
    project = f"fintessera-golden-{uuid4().hex[:8]}"
    env = {**os.environ, "FINTESSERA_API_PORT": str(args.api_port), "FINTESSERA_WEB_PORT": str(args.web_port)}
    api, web = (f"http://127.0.0.1:{port}" for port in (args.api_port, args.web_port))

    def compose(*parts, capture=False):
        process = subprocess.run(["docker", "compose", "-p", project, *parts],
                                 cwd=ROOT, env=env, capture_output=capture, text=True)
        if process.returncode and process.stderr:
            print(process.stderr.rstrip(), file=sys.stderr)
        process.check_returncode()
        return process.stdout.strip() if capture else None

    started = time.perf_counter()
    try:
        compose("up", "-d", "--build", "--wait")
        result = scenario(api, web, compose)
        if args.expanded or args.preview:
            result["expansion"] = expanded_scenario(api, compose)
        if args.preview:
            from preview_checks import run as verify_preview
            result["preview"] = verify_preview(api, web, compose)
            result["migration_rehearsal"] = rehearse_upgrade(compose)
        if args.expanded or args.preview:
            result["restore_rehearsal"] = rehearse_database(compose)
        if args.browser:
            result["browser"] = verify_browser(api, web, compose)
        if args.expanded or args.preview:
            result["credit_register"] = credit_scenario(api)
            result["bank_reconciliation"] = reconciliation_scenario(api, compose)
        if args.preview:
            result["customer_close"] = customer_close_scenario(api)
            result["net_settlement"] = net_settlement_scenario(api)
            from accounting_modules_acceptance import run as verify_accounting_modules
            result["accounting_modules"] = verify_accounting_modules(api)
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
        print(f"Acceptance passed in {time.perf_counter() - started:.2f}s. Evidence: {args.output}")
    finally:
        # The random project owns only the temporary synthetic volume created above.
        compose("down", "-v", "--rmi", "local")


if __name__ == "__main__":
    main()
