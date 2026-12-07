import json
from urllib.parse import unquote

import httpx
import pytest

from fintessera.connectors import ERPNext
from fintessera.erpnext_verify import ExpectedCompany, verify
from fintessera.ledger import LedgerError


def transport(*, wrong_company=False):
    prefix = "/api/resource/"
    company = "Synthetic Imports"
    day = "2026-07-01"
    accounts = [{"name": name, "company": company, "account_name": name, "root_type": root,
                 "account_currency": "INR", "disabled": 0, "is_group": 0}
                for name, root in (("Bank", "Asset"), ("Sales", "Income"), ("Payables", "Liability"), ("Costs", "Expense"))]
    invoice = {"company": company, "posting_date": day, "currency": "INR", "docstatus": 1, "is_return": 0}
    responses = {
        "Company": [{"name": company, "default_currency": "INR"}],
        "Account": accounts,
        "Sales Invoice": [invoice | {"name": "SI-01", "customer": "Fixture Customer", "grand_total": "324.50",
                                     "outstanding_amount": "124.50"}],
        "Purchase Invoice": [invoice | {"name": "PI-01", "supplier": "Fixture Supplier", "grand_total": "119.00",
                                         "outstanding_amount": "-0.25"}],
        "GL Entry": [{"name": f"GL-{index}", "company": company, "posting_date": day, "voucher_type": kind,
                      "voucher_no": value, "account": account, "debit": debit, "credit": credit, "is_cancelled": 0}
                     for index, (kind, value, account, debit, credit) in enumerate((
                         ("Sales Invoice", "SI-01", "Bank", "324.50", 0),
                         ("Sales Invoice", "SI-01", "Sales", 0, "324.50"),
                         ("Purchase Invoice", "PI-01", "Costs", 119, 0),
                         ("Purchase Invoice", "PI-01", "Payables", 0, 119)))],
    }

    def reply(request):
        assert request.method == "GET"
        assert request.url.path.startswith(prefix)
        resource = unquote(request.url.path.removeprefix(prefix))
        filters = json.loads(request.url.params["filters"])
        results = [record for record in responses[resource] if all(record[field] == value for field, _, value in filters)]
        if resource != "Company" and wrong_company:
            results = [record | {"company": "Other"} for record in results]
        start, size = (int(request.url.params[key]) for key in ("limit_start", "limit_page_length"))
        return httpx.Response(200, json={"data": results[start:start + size]})

    return ERPNext("https://books.example.test", "fixture-key", "fixture-secret", company, httpx.MockTransport(reply))


def test_populated_erpnext_harness_uses_exact_readbacks_and_normalized_amounts():
    manifest = ExpectedCompany.model_validate({
        "company": "Synthetic Imports", "minimum_accounts": 4,
        "invoices": [
            {"direction": "sale", "external_id": "SI-01", "total_minor": 32450, "outstanding_minor": 12450},
            {"direction": "purchase", "external_id": "PI-01", "total_minor": 11900, "outstanding_minor": -25},
        ],
        "vouchers": [{"type": "Sales Invoice", "identifier": "SI-01", "balanced_minor": 32450},
                     {"type": "Purchase Invoice", "identifier": "PI-01", "balanced_minor": 11900}],
    })
    result = verify(transport(), manifest, page_size=1)
    assert result["invoices"] == {"sale": 1, "purchase": 1}
    assert result["ledger_rows"] == 4 and result["verified_vouchers"] == result["verified_invoice_readbacks"] == 2
    with pytest.raises(LedgerError, match="outside the configured company"):
        verify(transport(wrong_company=True), manifest, page_size=1)
