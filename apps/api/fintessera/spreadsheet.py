"""Read the bounded FinTessera bank-statement workbook format."""

from datetime import date, datetime
from io import BytesIO
from zipfile import ZipFile

from openpyxl import load_workbook

MEDIA = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
HEADINGS = ("reference", "booked", "amount", "memo")


def extract(raw):
    if not raw.startswith(b"PK\x03\x04"):
        raise ValueError("Choose an XLSX workbook")
    with ZipFile(BytesIO(raw)) as archive:
        members = archive.infolist()
        if len(members) > 48 or sum(item.file_size for item in members) > 5 * 1024 * 1024:
            raise ValueError("The expanded workbook exceeds the supported limits")
        for item in members:
            key = item.filename.casefold()
            if "vbaproject" in key or "externallinks/" in key or "embeddings/" in key:
                raise ValueError("Workbooks with macros, embedded files or external workbook links are unsupported")
    workbook = load_workbook(BytesIO(raw), read_only=True, data_only=False, keep_links=False, keep_vba=False)
    try:
        if len(workbook.worksheets) != 1 or len(workbook.sheetnames) != 1:
            raise ValueError("Use exactly one worksheet")
        sheet = workbook.worksheets[0]
        # Ignore the declared dimension. Only real data may count against the row limits.
        sheet.reset_dimensions()
        rows = []
        for index, row in enumerate(sheet.iter_rows(), 1):
            if index > 501 or len(row) > 4 or any(cell.data_type in ("f", "e") for cell in row):
                raise ValueError("Use at most 500 four-column records without formulas or error cells")
            values = tuple(cell.value for cell in row)
            if index == 1:
                if values != HEADINGS:
                    raise ValueError("Use the reference, booked, amount, memo headers in that order")
                continue
            if all(value is None for value in values):
                continue
            if len(values) < 3:
                raise ValueError("Each record requires a reference, date and amount")
            ref, booked, amount, memo = (*values, None)[:4]
            if isinstance(booked, datetime) and booked.time() == datetime.min.time():
                booked = booked.date()
            if type(booked) is date:
                booked = booked.isoformat()
            if not isinstance(ref, str) or not isinstance(booked, str) or type(amount) not in (str, int):
                raise ValueError("Use a text reference, ISO date and a decimal amount stored as text")
            if memo is not None and not isinstance(memo, str):
                raise ValueError("Use text in the memo field")
            if any(value.lstrip().startswith(("=", "+", "-", "@")) for value in (ref, memo or "")):
                raise ValueError("Formula-like references and memos are unsupported")
            rows.append([ref, booked, str(amount), memo or ""])
        if not rows:
            raise ValueError("The workbook did not contain bank records")
        return rows
    finally:
        workbook.close()
