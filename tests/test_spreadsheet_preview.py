from io import BytesIO

from openpyxl import Workbook

from fintessera.spreadsheet import MEDIA
from tests.test_accounting import PREP, READ, client, url


def workbook(row):
    book = Workbook()
    book.active.append(["reference", "booked", "amount", "memo"])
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
