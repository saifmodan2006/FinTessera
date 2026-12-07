from io import BytesIO
from csv import DictReader
from datetime import date

from openpyxl import Workbook

from fintessera.spreadsheet import INVOICE_WORKBOOK, MEDIA, SCHEMAS, STATEMENT_WORKBOOK
from tests.test_accounting import OTHER, PREP, READ, client, url
from tests.test_subledger import settle


def workbook(row):
    return sheet(["reference", "booked", "amount", "memo"], [row])


def sheet(headings, rows):
    book = Workbook()
    book.active.append(headings)
    for row in rows:
        book.active.append(row)
    output = BytesIO()
    book.save(output)
    return output.getvalue()


def test_xlsx_import_preserves_exact_amounts_and_rejects_formulas(client):
    headers = {**PREP, "Content-Type": MEDIA}
    path = "/bank/import"
    source = workbook(["XLSX-01", "2026-07-10", "-121.05", "Synthetic stationery"])
    response = client.post(path, headers=headers, content=source)
    assert response.status_code == 201, response.text
    row = next(item for item in client.get("/bank", headers=READ).json() if item["reference"] == "xlsx-01")
    assert row["amount"] == -12105
    assert client.post(path, headers=headers, content=source).json()["duplicates"] == 1
    formula = workbook(["XLSX-02", "2026-07-10", "=1+2", "Synthetic stationery"])
    assert client.post(path, headers=headers, content=formula).status_code == 422
    float_amount = workbook(["XLSX-02", "2026-07-10", 3.33, "Synthetic stationery"])
    assert client.post(path, headers=headers, content=float_amount).status_code == 422


def test_invoice_and_supplier_statement_workbooks_and_accounting_exports(client):
    headers = {**PREP, "Content-Type": MEDIA}
    invoice = ["BOOK-001", "Workbook Supplier", "purchase", date(2026, 7, 8), date(2026, 7, 10), "INR", "121.05"]
    schema = SCHEMAS[INVOICE_WORKBOOK]
    path = "/documents/invoice-workbook"
    invalid = sheet(schema, [invoice, ["BOOK-002", *invoice[1:-1], 3.33]])
    assert client.post(path, headers=headers, content=invalid).status_code == 422
    duplicate = sheet(schema, [invoice, invoice])
    assert client.post(path, headers=headers, content=duplicate).status_code == 409
    assert all(run["evidence"].get("workbook_row") is None for run in client.get("/runs", headers=READ).json())
    raw = sheet(schema, [invoice])
    assert client.post(path, headers={**READ, "Content-Type": MEDIA}, content=raw).status_code == 403
    response = client.post(path, headers=headers, content=raw)
    assert response.status_code == 201, response.text
    [run] = response.json()
    assert run["status"] == "pending" and run["evidence"]["workbook_row"] == 2
    assert client.post(path, headers=headers, content=raw).status_code == 409
    journal = settle(client, run)
    statement = "/invoices/reconcile-statement-workbook?direction=purchase&party=Workbook%20Supplier&as_of=2026-07-22"
    statement_headers = {**READ, "Content-Type": MEDIA}
    statement_schema = SCHEMAS[STATEMENT_WORKBOOK]
    before = client.get("/evidence", headers=READ).json()
    compared = client.post(statement, headers=statement_headers, content=sheet(statement_schema, [["BOOK-001", 12105]]))
    assert compared.status_code == 200, compared.text
    assert compared.json()["lines"][0]["journal_id"] == journal["id"]
    assert compared.json()["difference_minor"] == 0
    assert client.get("/evidence", headers=READ).json() == before
    formula = sheet(statement_schema, [["BOOK-001", "=12100+5"]])
    assert client.post(statement, headers=statement_headers, content=formula).status_code == 422
    aging = client.get("/reports/aging.csv?direction=purchase&as_of=2026-07-22", headers=READ)
    assert aging.headers["content-type"].startswith("text/csv")
    assert next(row for row in DictReader(aging.text.splitlines()) if row["party"] == "Workbook Supplier")["overdue_1_30_minor"] == "12105"
    export = "/reports/journals.csv?start=2026-07-08&end=2026-07-08"
    rows = list(DictReader(client.get(export, headers=READ).text.splitlines()))
    assert len(rows) == 2 and {row["verification_path"] for row in rows} == {f"/journals/{journal['id']}/verification"}
    assert sum(int(row["debit_minor"]) for row in rows) == sum(int(row["credit_minor"]) for row in rows) == 12105
    assert list(DictReader(client.get(export, headers=OTHER).text.splitlines())) == []


def test_csv_escapes_formula_like_source_text(client):
    raw = b"reference,booked,amount,memo\nCSV-FORMULA,2026-07-22,11.00,=123\n"
    assert client.post("/bank/import", headers={**PREP, "Content-Type": "text/csv"}, content=raw).status_code == 201
    exported = client.get("/reports/exceptions.csv", headers=READ)
    row = next(item for item in DictReader(exported.text.splitlines()) if item["reference"] == "csv-formula")
    assert row["title"] == "'=123"
