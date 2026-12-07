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
    def invoice_readback(self, external_id: str) -> ExternalInvoice: ...


class ExternalCompany(Input):
    name: str
    default_currency: str


class ExternalOpenInvoice(Input):
    external_id: str
    source_company: str
    booked: date
    direction: Literal["purchase", "sale"]
    currency: Literal["INR"]
    party: str
    total_minor: int = Field(ge=0, le=LIMIT)
    outstanding_minor: int = Field(ge=-LIMIT, le=LIMIT)


class ExternalAccount(Input):
    external_id: str
    source_company: str
    name: str
    category: Literal["asset", "liability", "revenue", "expense", "equity"]
    currency: str = Field(pattern=r"^[A-Z]{3}$")


class ExternalLedgerEntry(Input):
    external_id: str
    source_company: str
    booked: date
    voucher_type: str
    voucher_no: str
    account: str
    currency: Literal["INR"] = "INR"
    debit_minor: int
    credit_minor: int


def capabilities():
    return [
        {"id": "local", "capabilities": ["journal_read", "approved_post", "readback"],
         "verification": "local integration tested"},
        {"id": "bank-csv", "capabilities": ["csv_import", "ofx_import", "xlsx_import", "exact_match", "group_match"],
         "verification": "fixture tested"},
        {"id": "tallyprime-xml", "capabilities": ["local_ledger_master_export_read"],
         "verification": "XML export contract fixtures only"},
        {"id": "erpnext", "capabilities": ["company_discovery", "account_discovery", "submitted_sales_invoice_read",
                                            "submitted_purchase_invoice_read", "invoice_balance_read", "active_general_ledger_read"],
         "verification": "HTTP contract fixtures only"},
    ]


class ERPNext:
    fields = ["name", "company", "posting_date", "currency", "grand_total", "total_taxes_and_charges", "customer"]

    def __init__(self, origin, api_key, api_secret, company, transport=None, *, allow_loopback=False):
        try:
            url = httpx.URL(origin)
        except httpx.InvalidURL:
            raise LedgerError("ERPNext origin is invalid") from None
        local_sandbox = allow_loopback and url.scheme == "http" and url.host in ("127.0.0.1", "::1")
        if ((url.scheme != "https" and not local_sandbox) or not url.host or url.userinfo or url.query or url.fragment
                or url.path != "/" or not api_key or not api_secret or not company.strip()):
            raise LedgerError("Use an HTTPS ERPNext origin and authorized read credentials with a company")
        if any(char.isspace() for char in api_key + api_secret):
            raise LedgerError("ERPNext credentials are invalid")
        self.url = url
        self.headers = {"Authorization": f"token {api_key}:{api_secret}", "Accept": "application/json"}
        self.company = company
        self.transport = transport

    def invoices(self, *, offset=0, limit=100):
        return self.read_invoices(offset=offset, limit=limit)

    def invoice_readback(self, external_id):
        if not isinstance(external_id, str) or not 1 <= len(external_id) <= 140:
            raise LedgerError("Provide the exact external invoice identifier")
        rows = self.read_invoices(external_id)
        if not rows:
            raise LedgerError("Submitted invoice not found for the configured company", 404)
        if len(rows) != 1 or rows[0].external_id != external_id:
            raise LedgerError("ERPNext invoice readback did not match the requested identifier", 502)
        return rows[0]

    def read_invoices(self, external_id=None, *, offset=0, limit=100):
        filters = [
            ["company", "=", self.company], ["docstatus", "=", 1], ["is_return", "=", 0], ["currency", "=", "INR"],
        ]
        if external_id is not None:
            filters.append(["name", "=", external_id])
        return self.read("Sales%20Invoice", self.fields, filters, "posting_date desc, name asc", lambda row: ExternalInvoice(
            external_id=row["name"], source_company=self.company_scope(row["company"]), booked=row["posting_date"],
            currency=row["currency"], total_minor=minor(row["grand_total"]),
            total_tax_minor=minor(row["total_taxes_and_charges"]), customer=row["customer"]),
            offset=offset, limit=limit)

    def open_invoice_records(self, direction, *, offset=0, limit=100, external_id=None):
        if direction not in ("purchase", "sale"):
            raise LedgerError("Choose purchase or sale invoices")
        resource, party = ("Purchase%20Invoice", "supplier") if direction == "purchase" else ("Sales%20Invoice", "customer")
        fields = ["name", "company", "posting_date", "currency", "grand_total", "outstanding_amount",
                  party, "is_return", "docstatus"]
        filters = [["company", "=", self.company], ["docstatus", "=", 1], ["is_return", "=", 0], ["currency", "=", "INR"]]
        if external_id is not None:
            filters.append(["name", "=", external_id])

        def normalize(row):
            if type(row["docstatus"]) is not int or row["docstatus"] != 1 or type(row["is_return"]) is not int or row["is_return"] != 0:
                raise ValueError("Expected a submitted, non-return invoice")
            return ExternalOpenInvoice(external_id=row["name"], source_company=self.company_scope(row["company"]),
                                       booked=row["posting_date"], direction=direction, currency=row["currency"], party=row[party],
                                       total_minor=minor(row["grand_total"]), outstanding_minor=minor(row["outstanding_amount"], signed=True))

        return self.read(resource, fields, filters, "posting_date desc, name asc", normalize, offset=offset, limit=limit)

    def companies(self):
        return self.read("Company", ["name", "default_currency"], [["name", "=", self.company]], "name asc",
                         lambda row: ExternalCompany(name=self.company_scope(row["name"]),
                                                     default_currency=row["default_currency"]))

    def accounts(self, *, offset=0, limit=100):
        return self.read("Account", ["name", "company", "account_name", "root_type", "account_currency"],
                         [["company", "=", self.company], ["disabled", "=", 0], ["is_group", "=", 0]],
                         "name asc", lambda row: ExternalAccount(
                             external_id=row["name"], source_company=self.company_scope(row["company"]),
                             name=row["account_name"], currency=row["account_currency"],
                             category="revenue" if row["root_type"] == "Income" else row["root_type"].lower()),
                         offset=offset, limit=limit)

    def general_ledger(self, *, offset=0, limit=100, voucher_type=None, voucher_no=None):
        companies = self.companies()
        if len(companies) != 1 or companies[0].default_currency != "INR":
            raise LedgerError("The configured INR company is unavailable to this credential", 409)
        filters = [["company", "=", self.company], ["is_cancelled", "=", 0]]
        if voucher_type and voucher_no:
            filters += [["voucher_type", "=", voucher_type], ["voucher_no", "=", voucher_no]]
        result = self.read("GL%20Entry", ["name", "company", "posting_date", "account", "voucher_type",
                                        "voucher_no", "debit", "credit", "is_cancelled"],
                         filters,
                         "posting_date desc, name asc", self.ledger_row, offset=offset, limit=limit)
        if voucher_type and voucher_no and any(row.voucher_type != voucher_type or row.voucher_no != voucher_no for row in result):
            raise LedgerError("ERPNext returned entries outside the requested voucher", 502)
        return result

    def ledger_row(self, row):
        if type(row["is_cancelled"]) is not int or row["is_cancelled"] != 0:
            raise ValueError
        return ExternalLedgerEntry(external_id=row["name"], source_company=self.company_scope(row["company"]),
                                   booked=row["posting_date"], account=row["account"], voucher_type=row["voucher_type"],
                                   voucher_no=row["voucher_no"], debit_minor=minor(row["debit"]),
                                   credit_minor=minor(row["credit"]))

    def company_scope(self, name):
        if name != self.company:
            raise LedgerError("ERPNext returned data outside the configured company", 502)
        return name

    def read(self, resource, fields, filters, order_by, normalize, *, offset=0, limit=100):
        if type(offset) is not int or offset < 0 or type(limit) is not int or not 1 <= limit <= 100:
            raise LedgerError("Use a nonnegative ERPNext offset and a page size between 1 and 100")
        params = {
            "fields": json.dumps(fields),
            "filters": json.dumps(filters),
            "limit_start": offset,
            "limit_page_length": limit,
            "order_by": order_by,
        }
        try:
            with httpx.Client(base_url=self.url, transport=self.transport, trust_env=False, timeout=8,
                              follow_redirects=False, headers=self.headers) as client:
                raw = self.download(client, resource, params)
            rows = json.loads(raw, parse_float=Decimal)["data"]
            if not isinstance(rows, list) or len(rows) > limit:
                raise ValueError
            result = [normalize(row) for row in rows]
            identifiers = {row["name"] for row in rows}
            if len(identifiers) != len(rows):
                raise LedgerError("ERPNext response contains duplicate external identifiers", 502)
            return result
        except httpx.HTTPStatusError as exc:
            if exc.response.status_code == 429:
                raise LedgerError("ERPNext rate limited this read. Wait before requesting another page", 429) from None
            raise LedgerError("ERPNext read failed. Check the origin, credentials and service status", 502) from None
        except httpx.HTTPError:
            raise LedgerError("ERPNext read failed. Check the origin, credentials and service status", 502) from None
        except (KeyError, TypeError, ValueError, ValidationError, InvalidOperation, RecursionError) as exc:
            if isinstance(exc, LedgerError):
                raise
            raise LedgerError("ERPNext returned an unsupported accounting response", 502) from None

    @staticmethod
    def download(client, resource, params):
        for attempt in range(2):
            try:
                with client.stream("GET", f"/api/resource/{resource}", params=params) as response:
                    if attempt == 0 and response.status_code in (502, 503, 504) and "Retry-After" not in response.headers:
                        continue
                    response.raise_for_status()
                    raw = bytearray()
                    for chunk in response.iter_bytes():
                        if len(raw) + len(chunk) > 1_048_576:
                            raise LedgerError("ERPNext response exceeded 1 MiB", 502)
                        raw.extend(chunk)
                    return raw
            except (httpx.ConnectError, httpx.ConnectTimeout):
                if attempt:
                    raise


def minor(value, *, signed=False):
    if isinstance(value, bool) or not isinstance(value, (str, int, Decimal)):
        raise ValueError
    amount = Decimal(value) * 100
    if not amount.is_finite() or not (-LIMIT if signed else 0) <= amount <= LIMIT or amount != amount.to_integral_value():
        raise ValueError
    return int(amount)


def erpnext_from_env():
    return ERPNext(*(os.environ.get(f"FINTESSERA_ERPNEXT_{key}", "")
                     for key in ("ORIGIN", "KEY", "SECRET", "COMPANY")))
