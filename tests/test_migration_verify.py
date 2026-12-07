from copy import deepcopy
from csv import DictWriter
import json
import os
from pathlib import Path
import subprocess
import sys

from fintessera.migration_verify import Comparison, FORMATS, compare
from tests.test_accounting import READ, client, url


def sample():
    day = "2026-07-01"
    return {
        "accounts": [{"code": code, "kind": kind} for code, kind in (
            ("bank", "asset"), ("debtors", "asset"), ("sales", "revenue"), ("capital", "equity"))],
        "opening_balances": [
            {"account": "bank", "currency": "INR", "amount_minor": 2000},
            {"account": "capital", "currency": "INR", "amount_minor": -2000},
        ],
        "journals": [{"external_id": identifier, "booked": day, "currency": "INR", "account": code,
                      "debit_minor": debit, "credit_minor": credit}
                     for identifier, code, debit, credit in (
                         ("SALE-01", "debtors", 10000, 0), ("SALE-01", "sales", 0, 10000),
                         ("PAY-01", "bank", 4000, 0), ("PAY-01", "debtors", 0, 4000))],
        "invoices": [{"external_id": "INV-01", "booked": day, "currency": "INR", "party": "Studio",
                      "direction": "sale", "total_minor": 10000, "journal_id": "SALE-01"}],
        "allocations": [{"external_id": "ALLOC-01", "invoice_id": "INV-01", "journal_id": "PAY-01",
                         "currency": "INR", "amount_minor": 4000}],
        "periods": [{"start": "2026-07-01", "end": "2026-07-31", "locked": True}],
    }


def write_tables(directory, data):
    directory.mkdir()
    for table, fields in data.items():
        with (directory / f"{table}.csv").open("w", newline="", encoding="utf-8") as handle:
            writer = DictWriter(handle, fieldnames=list(FORMATS[table].model_fields))
            writer.writeheader()
            writer.writerows({key: str(value).lower() if isinstance(value, bool) else value
                              for key, value in row.items()} for row in fields)


def create_action_fixture():
    root = Path(os.environ["RUNNER_TEMP"])
    write_tables(root / "migration-source", sample())
    write_tables(root / "migration-target", sample())


def test_compare_migration_and_tenant_authenticated_api(client):
    source = sample()
    target = deepcopy(source)
    target["accounts"][0]["code"] = "operating"
    target["opening_balances"][0]["account"] = "operating"
    target["journals"][2]["account"] = "operating"
    values = {"source": source, "target": target, "account_mapping": {"bank": "operating"}}
    match = compare(Comparison.model_validate(values))
    assert match["status"] == "matched" and match["counts"]["journal_lines"] == {"source": 4, "target": 4}
    target["allocations"][0]["amount_minor"] = 4001
    target["invoices"][0]["journal_id"] = "unavailable"
    values["tolerance_minor"] = {"INR": 1}
    path = "/migration/verify"
    assert client.post(path, json=values).status_code == 401
    before = client.get("/evidence", headers=READ).json()
    response = client.post(path, headers=READ, json=values)
    assert response.status_code == 200, response.text
    report = response.json()
    assert report["status"] == "differences"
    categories = {item["category"]: item for item in report["findings"]}
    assert categories["payment_overallocated"]["severity"] == "critical"
    assert categories["missing_invoice_journal"]["side"] == "target"
    assert categories["counterparty_balances"]["target"] == 5999
    assert categories["counterparty_balances"]["severity"] == "info"
    assert len(report["fingerprints"]["target"]) == 64
    assert client.get("/evidence", headers=READ).json() == before


def test_csv_and_connector_contract_cli(tmp_path):
    source, target = (tmp_path / name for name in ("source", "target"))
    write_tables(source, sample())
    write_tables(target, {key: value for key, value in sample().items() if key != "invoices"})
    (target / "sales_invoices.json").write_text(json.dumps([{
        "external_id": "INV-01", "company": "Synthetic", "customer": "Studio", "booked": "2026-07-01",
        "currency": "INR", "total_minor": 10000, "source_sha256": "0" * 64,
    }]), encoding="utf-8")
    link = target / "invoice_journal_links.csv"
    link.write_text("external_id,journal_id\nINV-01,SALE-01\n", encoding="utf-8")
    command = [sys.executable, "-m", "fintessera", "verify-migration", str(source), str(target)]
    match = subprocess.run(command, capture_output=True, text=True, check=False)
    assert match.returncode == 0, match.stderr
    assert json.loads(match.stdout)["status"] == "matched"
    link.write_text("external_id,journal_id\n", encoding="utf-8")
    difference = subprocess.run(command, capture_output=True, text=True, check=False)
    assert difference.returncode == 2, difference.stderr
    assert json.loads(difference.stdout)["status"] == "differences"
