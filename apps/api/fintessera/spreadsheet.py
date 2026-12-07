"""Read bounded accounting workbooks in the isolated document worker."""

from datetime import date, datetime
from io import BytesIO
from zipfile import ZipFile

from openpyxl import load_workbook

MEDIA = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
HEADINGS = ("reference", "booked", "amount", "memo")
INVOICE_WORKBOOK = "fintessera-invoice-workbook"
STATEMENT_WORKBOOK = "fintessera-statement-workbook"
SCHEMAS = {
    INVOICE_WORKBOOK: ("number", "party", "direction", "booked", "due", "currency", "total"),
    STATEMENT_WORKBOOK: ("invoice", "outstanding_minor"),
}


def records(raw, headings, limit):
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
            if index > limit + 1 or len(row) > len(headings) or any(cell.data_type in ("f", "e") for cell in row):
                raise ValueError(f"Use up to {limit} rows with the template columns and no formula or error cells")
            values = tuple(cell.value for cell in row)
            if index == 1:
                if values != headings:
                    raise ValueError("Use these headers in order: " + ", ".join(headings))
                continue
            if all(value is None for value in values):
                continue
            rows.append((index, dict(zip(headings, values))))
        if not rows:
            raise ValueError("The workbook did not contain accounting records")
        return rows
    finally:
        workbook.close()


def date_text(value):
    if isinstance(value, datetime) and value.time() == datetime.min.time():
        value = value.date()
    return value.isoformat() if type(value) is date else value


def extract(raw):
    result = []
    for _, row in records(raw, HEADINGS, 500):
        ref, booked, amount, memo = (row.get(field) for field in HEADINGS)
        booked = date_text(booked)
        if not isinstance(ref, str) or not isinstance(booked, str) or type(amount) not in (str, int):
            raise ValueError("Use a text reference, ISO date and a decimal amount stored as text")
        if memo is not None and not isinstance(memo, str):
            raise ValueError("Use text in the memo field")
        if any(value.lstrip().startswith(("=", "+", "-", "@")) for value in (ref, memo or "")):
            raise ValueError("Formula-like references and memos are unsupported")
        result.append([ref, booked, str(amount), memo or ""])
    return result


def extract_accounting_rows(raw, kind):
    result = []
    for index, fields in records(raw, SCHEMAS[kind], 100 if kind == INVOICE_WORKBOOK else 500):
        if kind == INVOICE_WORKBOOK:
            for name in ("booked", "due"):
                fields[name] = date_text(fields.get(name))
            total = fields.get("total")
            if type(total) in (str, int):
                fields["total"] = str(total)
        else:
            amount = fields.get("outstanding_minor")
            if isinstance(amount, str) and amount.isascii() and amount.isdecimal() and len(amount) <= 13:
                fields["outstanding_minor"] = int(amount)
        if any(value is not None and type(value) not in (str, int) for value in fields.values()):
            raise ValueError(f"Use text or integer values and valid dates in row {index}")
        result.append({"row": index, "fields": fields})
    return result
