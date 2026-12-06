import json

import httpx
import pytest

from fintessera.connectors import ERPNext
from fintessera.ledger import LedgerError


RECORD = {"name": "SINV-0001", "company": "Riverstone", "posting_date": "2026-07-08", "currency": "INR",
          "grand_total": 1180.05, "total_taxes_and_charges": 180.05, "customer": "Fixture Customer"}


def adapter(handler, origin="https://erp.example.test"):
    return ERPNext(origin, "fixture-key", "fixture-secret", "Riverstone", httpx.MockTransport(handler))


def test_erpnext_list_normalizes_amounts_and_preserves_provenance():
    def respond(request):
        assert request.method == "GET"
        assert request.url.path == "/api/resource/Sales Invoice"
        assert request.headers["Authorization"] == "token fixture-key:fixture-secret"
        assert ["company", "=", "Riverstone"] in json.loads(request.url.params["filters"])
        assert ["docstatus", "=", 1] in json.loads(request.url.params["filters"])
        return httpx.Response(200, json={"data": [RECORD]})
    [invoice] = adapter(respond).invoices()
    assert (invoice.external_id, invoice.source_company, invoice.total_minor, invoice.total_tax_minor) == (
        "SINV-0001", "Riverstone", 118005, 18005)


@pytest.mark.parametrize("record", [
    {**RECORD, "company": "Another company"},
    {**RECORD, "grand_total": "1.001"},
    {**RECORD, "grand_total": True},
    {**RECORD, "currency": "USD"},
])
def test_erpnext_rejects_inconsistent_responses(record):
    with pytest.raises(LedgerError):
        adapter(lambda _: httpx.Response(200, json={"data": [record]})).invoices()


def test_erpnext_requires_https_and_does_not_follow_redirects():
    with pytest.raises(LedgerError):
        adapter(lambda _: None, "http://erp.example.test")
    calls = []
    def redirect(request):
        calls.append(request)
        return httpx.Response(302, headers={"Location": "https://another.example.test/data"})
    with pytest.raises(LedgerError):
        adapter(redirect).invoices()
    assert len(calls) == 1


def test_erpnext_reads_company_and_ledger_with_currency_boundary():
    def respond(request):
        filters = json.loads(request.url.params["filters"])
        if request.url.path.endswith("/Company"):
            assert filters == [["name", "=", "Riverstone"]]
            return httpx.Response(200, json={"data": [{"name": "Riverstone", "default_currency": "INR"}]})
        assert request.url.path.endswith("/GL Entry")
        assert filters == [["company", "=", "Riverstone"], ["is_cancelled", "=", 0]]
        return httpx.Response(200, json={"data": [{"name": "GL-01", "company": "Riverstone",
            "posting_date": "2026-07-08", "account": "Bank", "voucher_type": "Journal Entry",
            "voucher_no": "JRN-01", "debit": "100.09", "credit": 0, "is_cancelled": 0}]})

    [entry] = adapter(respond).general_ledger()
    assert entry.debit_minor == 10009
    assert entry.credit_minor == 0
    assert entry.currency == "INR"
    with pytest.raises(LedgerError):
        adapter(lambda _: httpx.Response(200, json={"data": [{"name": "Riverstone", "default_currency": "USD"}]})).general_ledger()


def test_erpnext_exact_readback_retries_only_transient_reads():
    attempts = []

    def respond(request):
        attempts.append(request.method)
        assert ["name", "=", RECORD["name"]] in json.loads(request.url.params["filters"])
        if len(attempts) == 1:
            return httpx.Response(503)
        return httpx.Response(200, json={"data": [RECORD]})

    assert adapter(respond).invoice_readback(RECORD["name"]).total_minor == 118005
    assert attempts == ["GET", "GET"]
    for rows in ([RECORD, RECORD], [{**RECORD, "name": "wrong"}]):
        with pytest.raises(LedgerError):
            adapter(lambda _: httpx.Response(200, json={"data": rows})).invoice_readback(RECORD["name"])


def test_erpnext_active_posting_accounts_preserve_currency_and_company():
    account = {"name": "Sales - R", "company": "Riverstone", "account_name": "Sales",
               "root_type": "Income", "account_currency": "INR"}

    def respond(request):
        assert request.url.path == "/api/resource/Account"
        assert json.loads(request.url.params["filters"]) == [
            ["company", "=", "Riverstone"], ["disabled", "=", 0], ["is_group", "=", 0],
        ]
        return httpx.Response(200, json={"data": [account]})

    [result] = adapter(respond).accounts()
    assert (result.external_id, result.category, result.currency) == ("Sales - R", "revenue", "INR")
    with pytest.raises(LedgerError):
        adapter(lambda _: httpx.Response(200, json={"data": [{**account, "company": "Other"}]})).accounts()


def test_erpnext_pages_preserve_order_and_validate_bounds():
    names = ["Account A", "Account B", "Account C"]
    calls = []

    def respond(request):
        assert request.url.params["order_by"] == "name asc"
        start, limit = (int(request.url.params[key]) for key in ("limit_start", "limit_page_length"))
        calls.append((start, limit))
        return httpx.Response(200, json={"data": [
            {"name": name, "company": "Riverstone", "account_name": name, "root_type": "Asset",
             "account_currency": "INR"} for name in names[start:start + limit]
        ]})

    reader = adapter(respond)
    assert [row.external_id for row in reader.accounts(limit=2)] == names[:2]
    assert [row.external_id for row in reader.accounts(offset=2, limit=2)] == names[2:]
    with pytest.raises(LedgerError):
        reader.accounts(offset=-1)
    with pytest.raises(LedgerError):
        reader.accounts(limit=101)
    assert calls == [(0, 2), (2, 2)]


def test_erpnext_rate_limit_is_structured_and_is_not_retried():
    calls = []

    def respond(request):
        calls.append(request.method)
        return httpx.Response(429, headers={"Retry-After": "30"})

    with pytest.raises(LedgerError) as error:
        adapter(respond).invoices(offset=10, limit=5)
    assert error.value.status == 429
    assert calls == ["GET"]
