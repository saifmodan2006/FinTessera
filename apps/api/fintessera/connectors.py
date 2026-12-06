from datetime import date
from decimal import Decimal, InvalidOperation
import json
import os
from typing import Literal, Protocol

import httpx
from pydantic import Field, ValidationError

from .ledger import LedgerError
from .schemas import Input, LIMIT


class ExternalInvoice(Input):
    connector: Literal["erpnext"] = "erpnext"
    external_id: str
    source_company: str
    booked: date
    currency: Literal["INR"]
    total_minor: int = Field(ge=0, le=LIMIT)
    total_tax_minor: int = Field(ge=0, le=LIMIT)
    customer: str


class InvoiceConnector(Protocol):
    def invoices(self) -> list[ExternalInvoice]: ...


def capabilities():
    return [
        {"id": "local", "capabilities": ["journal_read", "approved_post", "readback"],
         "verification": "local integration tested"},
        {"id": "bank-csv", "capabilities": ["csv_import", "ofx_import", "xlsx_import", "exact_match", "group_match"],
         "verification": "fixture tested"},
        {"id": "tallyprime-xml", "capabilities": ["local_ledger_master_export_read"],
         "verification": "XML export contract fixtures only"},
        {"id": "erpnext", "capabilities": ["submitted_sales_invoice_read"],
         "verification": "HTTP contract fixtures only"},
    ]


class ERPNext:
    fields = ["name", "company", "posting_date", "currency", "grand_total", "total_taxes_and_charges", "customer"]

    def __init__(self, origin, api_key, api_secret, company, transport=None):
        try:
            url = httpx.URL(origin)
        except httpx.InvalidURL:
            raise LedgerError("ERPNext origin is invalid") from None
        if (url.scheme != "https" or not url.host or url.userinfo or url.query or url.fragment
                or url.path != "/" or not api_key or not api_secret or not company.strip()):
            raise LedgerError("Use an HTTPS ERPNext origin and authorized read credentials with a company")
        if any(char.isspace() for char in api_key + api_secret):
            raise LedgerError("ERPNext credentials are invalid")
        self.url = url
        self.headers = {"Authorization": f"token {api_key}:{api_secret}", "Accept": "application/json"}
        self.company = company
        self.transport = transport

    def invoices(self):
        params = {
            "fields": json.dumps(self.fields),
            "filters": json.dumps([["company", "=", self.company], ["docstatus", "=", 1],
                                   ["is_return", "=", 0], ["currency", "=", "INR"]]),
            "limit_page_length": 100,
            "order_by": "posting_date desc, name asc",
        }
        try:
            with httpx.Client(base_url=self.url, transport=self.transport, trust_env=False, timeout=8,
                              follow_redirects=False, headers=self.headers) as client:
                with client.stream("GET", "/api/resource/Sales%20Invoice", params=params) as response:
                    response.raise_for_status()
                    raw = bytearray()
                    for chunk in response.iter_bytes():
                        if len(raw) + len(chunk) > 1_048_576:
                            raise LedgerError("ERPNext response exceeded 1 MiB", 502)
                        raw.extend(chunk)
            rows = json.loads(raw, parse_float=Decimal)["data"]
            if not isinstance(rows, list) or len(rows) > 100:
                raise ValueError
            invoices = [ExternalInvoice(external_id=row["name"], source_company=row["company"],
                         booked=row["posting_date"], currency=row["currency"],
                         total_minor=minor(row["grand_total"]),
                         total_tax_minor=minor(row["total_taxes_and_charges"]),
                         customer=row["customer"]) for row in rows]
            if any(item.source_company != self.company for item in invoices):
                raise LedgerError("ERPNext returned data outside the configured company", 502)
            return invoices
        except httpx.HTTPError:
            raise LedgerError("ERPNext read failed. Check the origin, credentials and service status", 502) from None
        except (KeyError, TypeError, ValueError, ValidationError, InvalidOperation, RecursionError) as exc:
            if isinstance(exc, LedgerError):
                raise
            raise LedgerError("ERPNext returned an unsupported invoice response", 502) from None


def minor(value):
    if isinstance(value, bool) or not isinstance(value, (str, int, Decimal)):
        raise ValueError
    amount = Decimal(value) * 100
    if not amount.is_finite() or not 0 <= amount <= LIMIT or amount != amount.to_integral_value():
        raise ValueError
    return int(amount)


def erpnext_from_env():
    return ERPNext(*(os.environ.get(f"FINTESSERA_ERPNEXT_{key}", "")
                     for key in ("ORIGIN", "KEY", "SECRET", "COMPANY")))
