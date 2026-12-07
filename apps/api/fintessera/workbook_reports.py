"""Spreadsheet-safe exports with explicit minor units and source references."""

import csv
from io import StringIO

from fastapi.responses import Response
from sqlalchemy import and_, select

from . import exceptions, subledger
from .ledger import LedgerError
from .models import Journal, Line


def cell(value):
    if isinstance(value, str) and value.lstrip().lstrip("\ufeff").lstrip().startswith(("=", "+", "-", "@")):
        return "'" + value
    return value


def attachment(name, headings, rows):
    output = StringIO(newline="")
    writer = csv.writer(output)
    writer.writerow(headings)
    for row in rows:
        writer.writerow(map(cell, row))
    return Response(output.getvalue(), media_type="text/csv",
                    headers={"Content-Disposition": f'attachment; filename="{name}.csv"'})


def aging(db, tenant, direction, as_of):
    report = subledger.aging(db, tenant, direction, as_of)
    columns = ("current", "overdue_1_30", "overdue_31_60", "overdue_61_90", "overdue_91_plus", "unknown_due",
               "outstanding_minor", "invoice_count")
    headings = ("party", "as_of", "currency", *(key + "_minor" for key in columns[:6]), *columns[6:])
    rows = [(party.party, report.as_of.isoformat(), "INR", *(getattr(party, key) for key in columns))
            for party in report.parties]
    return attachment(f"{direction}-aging", headings, rows)


def journals(db, tenant, start, end):
    query = (select(Journal.id, Journal.booked, Journal.currency, Journal.memo, Line.position, Line.account,
                    Line.debit, Line.credit)
             .join(Line, and_(Line.tenant == Journal.tenant, Line.journal_id == Journal.id))
             .where(Journal.tenant == tenant, Journal.booked.between(start, end))
             .order_by(Journal.booked, Journal.id, Line.position).limit(10001))
    rows = db.execute(query).all()
    if len(rows) > 10000:
        raise LedgerError("Select a shorter period to export up to 10,000 journal lines", 422)
    return attachment("journals", ("journal_id", "booked", "currency", "memo", "position", "account", "debit_minor",
                                   "credit_minor", "verification_path"),
                      ((*row, f"/journals/{row.id}/verification") for row in rows))


def exception_report(db, tenant):
    headings = ("kind", "reference", "title", "state", "action")
    return attachment("exceptions", headings, ([item[key] for key in headings] for item in exceptions.inbox(db, tenant)))
