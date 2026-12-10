"""Developer-preview integration checks for the disposable golden Compose project."""

from http.cookiejar import CookieJar
from io import BytesIO
import json
import time
from urllib.error import HTTPError
from urllib.request import build_opener, HTTPCookieProcessor, Request

from golden import APPROVER, OTHER, PREP, READER, ROOT, request


MEMBER_FIXTURE = """
from argparse import Namespace
from datetime import date
from secrets import token_urlsafe
import json
from fintessera.access import AccountInput, administer
from fintessera.cli import provision
from fintessera.db import database
from fintessera.organizations import create, change_read_grant
_, sessions = database()
password = token_urlsafe(24)
with sessions.begin() as db:
    organization = create(db, "Synthetic acceptance firm").id
    workspace = provision(db, Namespace(name="Isolated acceptance fixture", start=date(2026, 4, 1),
                          end=date(2027, 3, 31), managed=True, organization=organization))["workspace"]
    client_company = provision(db, Namespace(name="Synthetic client books", start=date(2026, 4, 1),
                               end=date(2027, 3, 31), managed=True, organization=organization))["workspace"]
    administer(db, workspace, "acceptance-check", operation="enroll", role="reviewer",
               account=AccountInput(username="acceptance-check", password=password))
    change_read_grant(db, workspace, "acceptance-check", client_company, enable=True)
print(json.dumps({"workspace": workspace, "username": "acceptance-check", "password": password,
                  "client_company": client_company}))
"""


def portfolio_fixture(compose):
    return json.loads(compose("exec", "-T", "api", "python", "-c", MEMBER_FIXTURE, capture=True))


def session_checks(web, compose):
    fixture = portfolio_fixture(compose)
    credentials = {key: fixture[key] for key in ("workspace", "username", "password")}
    cookies = CookieJar()
    browser = build_opener(HTTPCookieProcessor(cookies))

    def call(path, payload=None, origin=None, expected=200):
        headers = {"Content-Type": "application/json"}
        if origin is not None:
            headers["Origin"] = origin
        req = Request(web + "/api/books" + path, headers=headers,
                      data=json.dumps(payload).encode() if payload is not None else None)
        try:
            result = browser.open(req, timeout=15)
        except HTTPError as exc:
            result = exc
        with result:
            data = json.load(result)
            assert result.code == expected, (path, result.code, expected, data)
            return data, result.headers

    call("/auth/login", credentials, "https://foreign.invalid", expected=403)
    result, headers = call("/auth/login", credentials, web)
    assert result == {"signed_in": True}
    flags = headers.get("Set-Cookie", "").lower()
    assert "httponly" in flags and "samesite=strict" in flags
    assert call("/workspace")[0]["id"] == credentials["workspace"]
    assert call("/journals")[0] == []
    call("/auth/logout", {}, "https://foreign.invalid", expected=403)
    call("/auth/logout", {}, web)
    call("/workspace", expected=401)
    return {"secure_browser_transport": "HttpOnly SameSite cookie over loopback", "cross_origin_denied": True,
            "separate_workspace_read": True, "session_revoked": True}


def worksheet_fixture(compose, headings, rows):
    workbook = f"""
from io import BytesIO
from base64 import b64encode
from openpyxl import Workbook
book = Workbook()
book.active.append({headings!r})
for row in {rows!r}:
    book.active.append(row)
data = BytesIO()
book.save(data)
print(b64encode(data.getvalue()).decode())
"""
    from base64 import b64decode
    return b64decode(compose("exec", "-T", "parser", "python", "-c", workbook, capture=True))


def run(api, web, compose):
    name = "preview-branch"
    definition = {"title": "Preview scheduled branching", "nodes": [
        {"kind": "trial_balance"}, {"kind": "branch", "balanced_next": 4, "unbalanced_next": 3},
        {"kind": "bank_review"}, {"kind": "human_review"}, {"kind": "invoice_review"}]}
    request(api, f"/workflows/{name}", token=PREP, payload={"expected_version": 0, "definition": definition},
            method="PUT", status=201)
    schedule = request(api, f"/workflows/{name}/1/schedule", token=PREP, payload={"every_seconds": 60}, status=201)
    close_name = "preview-close-packet"
    close_definition = {"title": "July close preparation", "nodes": [
        {"kind": "month_end_packet", "period_start": "2026-07-01", "period_end": "2026-07-31"},
        {"kind": "human_review"},
    ]}
    request(api, f"/workflows/{close_name}", token=PREP,
            payload={"expected_version": 0, "definition": close_definition}, method="PUT", status=201)
    close_schedule = request(api, f"/workflows/{close_name}/1/schedule", token=PREP,
                             payload={"every_seconds": 60}, status=201)
    compose("restart", "scheduler")
    parser = compose("exec", "-T", "parser", "python", "-c", """
import os
from pathlib import Path
assert os.getuid() != 0
assert not os.getenv('FINTESSERA_DATABASE_URL')
assert set(Path('/sys/class/net').iterdir()) <= {Path('/sys/class/net/lo')}
assert os.statvfs('/').f_flag & os.ST_RDONLY
print('isolation verified')
""", capture=True)
    assert parser == "isolation verified"
    access = session_checks(web, compose)
    xlsx = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    bank = worksheet_fixture(compose, ("reference", "booked", "amount", "memo"),
                             [("PREVIEW-XLSX-1", "2026-07-08", "-19.25", "Synthetic stationery")])
    statement = request(api, "/bank/import", token=PREP, payload=bank, content_type=xlsx, status=201)
    assert statement["inserted"] == 1
    cash = request(api, "/bank", token=READER)
    assert next(row for row in cash if row["reference"] == "preview-xlsx-1")["amount"] == -1925
    request(api, "/fx/rates", token=APPROVER, status=201, payload={"booked": "2026-07-08", "currency": "USD",
            "inr_per_unit": "84.005", "source": "Synthetic preview quote"})
    invoice = request(api, "/fx/invoices", token=PREP, status=201, payload={"booked": "2026-07-08", "currency": "USD",
            "amount": "123.45", "number": "PREVIEW-USD", "party": "Synthetic vendor", "direction": "purchase"})
    original = invoice["evidence"]["fx"]
    assert original["original_minor"] == 12345 and original["base_minor"] == 1037042
    path = f"/runs/{invoice['id']}"
    approval = request(api, path + "/approve", token=APPROVER, payload={"digest": invoice["digest"]})
    posted = request(api, path + "/execute", token=APPROVER, payload={"token": approval["token"]})
    assert posted["status"] == "verified"
    assert sum(item["debit"] for item in posted["journal"]["lines"]) == 1037042
    deadline = time.monotonic() + 75
    while time.monotonic() < deadline:
        executions = request(api, "/workflow-runs", token=READER)
        matching = next((item for item in executions if item["slug"] == name), None)
        closing = next((item for item in executions if item["slug"] == close_name), None)
        if matching and closing and matching["status"] == closing["status"] == "awaiting_review":
            break
        time.sleep(1)
    else:
        raise AssertionError("Restarted schedule did not reach the human checkpoint")
    assert len([item for item in executions if item["slug"] == name]) == 1
    assert [item["kind"] for item in matching["results"]] == ["trial_balance", "branch"]
    checkpoint_path = f"/workflow-runs/{matching['id']}/advance"
    request(api, checkpoint_path, token=PREP, payload={"checkpoint": 3}, status=403)
    request(api, checkpoint_path, token=OTHER, payload={"checkpoint": 3}, status=404)
    request(api, checkpoint_path, token=APPROVER, payload={"checkpoint": 3})
    for _ in range(15):
        result = request(api, f"/workflow-runs/{matching['id']}", token=READER)
        if result["status"] == "completed":
            break
        time.sleep(1)
    else:
        raise AssertionError("Scheduled workflow did not resume after separate review")
    request(api, f"/workflow-schedules/{schedule['id']}/disable", token=PREP, payload=b"")
    close_path = f"/workflow-runs/{closing['id']}"
    request(api, close_path + "/advance", token=PREP, payload={"checkpoint": 1}, status=403)
    request(api, close_path + "/advance", token=APPROVER, payload={"checkpoint": 1})
    package = request(api, close_path + "/close-package", token=READER)
    assert package["status"] == "completed" and package["packet"]["exceptions"]["unverified_journals"] == 0
    assert package["review"]["snapshot_sha256"] == package["packet"]["snapshot_sha256"]
    trial = package["packet"]["trial_balance"]
    assert trial["debits"] == trial["credits"]
    request(api, f"/workflow-schedules/{close_schedule['id']}/disable", token=PREP, payload=b"")
    invoice_template = ("number", "party", "direction", "booked", "due", "currency", "total")
    invoice_file = worksheet_fixture(compose, invoice_template,
                                     [("PREVIEW-BOOK", "Synthetic vendor", "purchase", "2026-08-01", None, "INR", "43.22")])
    [workbook_run] = request(api, "/documents/invoice-workbook", token=PREP, payload=invoice_file,
                             content_type=xlsx, status=201)
    assert workbook_run["status"] == "pending" and workbook_run["evidence"]["workbook_row"] == 2
    statement_file = worksheet_fixture(compose, ("invoice", "outstanding_minor"),
                                       [("REV-0000000000000", 22400)])
    statement_path = "/invoices/reconcile-statement-workbook?direction=purchase&party=Copper%20Finch%20Studio&as_of=2026-07-12"
    matched_statement = request(api, statement_path, token=READER, payload=statement_file, content_type=xlsx)
    assert matched_statement["difference_minor"] == 0 and matched_statement["lines"][0]["status"] == "matched"
    return {"document_worker": parser, "session": access, "workbook": statement, "foreign_invoice": original,
            "scheduled_workflow": result, "scheduled_close_package": package,
            "invoice_workbook_draft": workbook_run["id"], "statement_workbook_comparison": matched_statement}
