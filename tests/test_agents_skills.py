from pathlib import Path

from fintessera.skill_registry import discover
from tests.test_accounting import client, READ, url


def test_read_only_agents(client):
    assert len(client.get("/agents", headers=READ).json()) == 14
    before = client.get("/evidence", headers=READ).json()
    for name in ("audit", "financial-reporting", "bank-reconciliation", "accounts-payable", "accounts-receivable", "month-end-review", "invoice-intake", "workflow-recovery"):
        response = client.post(f"/agents/{name}", headers=READ, content=b"")
        assert response.status_code == 200, response.text
        assert response.json()["model_calls"] == 0
        assert response.json()["result"]["escalate"] == (name in ("bank-reconciliation", "month-end-review"))
    assert client.get("/evidence", headers=READ).json() == before


def test_portable_skill_manifest():
    root = Path(__file__).parents[1] / "skills"
    names = {record["name"] for record in discover(root)}
    assert names == {"bank-reconciliation", "journal-entry", "trial-balance", "voucher-readback-verification",
                     "invoice-document-review", "payment-allocation", "grouped-bank-review", "month-end-review",
                     "foreign-invoice-quote", "scheduled-workflow-review", "bank-workbook-import", "mcp-journal-draft",
                     "duplicate-detection", "report-evidence", "foreign-settlement",
                     "accounts-payable-review", "accounts-receivable-review", "advance-credit-review",
                     "migration-verification", "budget-variance", "cash-flow-verification",
                     "cash-forecast-review", "multi-company-review", "fixed-asset-review", "inventory-valuation-review",
                     "stripe-payout-review"}
    for name in names:
        assert (root / name / "examples" / "example.md").is_file()
        assert (root / name / "tests" / "cases.md").is_file()

def test_skill_installer_copies_only_reviewed_documents(tmp_path, monkeypatch):
    import pytest

    from fintessera.ledger import LedgerError
    from fintessera import skill_registry
    from fintessera.skill_registry import install

    root = Path(__file__).parents[1] / "skills"
    monkeypatch.setattr(skill_registry, "version", lambda _: skill_registry.bundle(root)["requires_fintessera"])
    record = install(root, "payment-allocation", tmp_path)
    files = Path(record["installed"])
    assert (files / "SKILL.md").read_bytes() == (root / "payment-allocation" / "SKILL.md").read_bytes()
    assert len([file for file in files.rglob("*") if file.is_file()]) == 3
    with pytest.raises(LedgerError):
        install(root, "payment-allocation", tmp_path)
    with pytest.raises(LedgerError):
        install(root, "../unexpected", tmp_path)


def test_pin_permission_inspection_and_exact_removal(tmp_path, monkeypatch):
    import pytest

    from fintessera.ledger import LedgerError
    from fintessera import skill_registry
    from fintessera.skill_registry import inspect, install, remove

    root = Path(__file__).parents[1] / "skills"
    name = "accounts-payable-review"
    item = inspect(root, name)
    assert item["accounting_checks"] == ["accounts-payable"]
    assert item["check_permissions"] == ["ledger:read"]
    with pytest.raises(LedgerError):
        install(root, name, tmp_path, item["sha256"], "0.0.0")
    monkeypatch.setattr(skill_registry, "version", lambda _: "0.0.0")
    with pytest.raises(LedgerError):
        install(root, name, tmp_path, item["sha256"], item["bundle_version"])
    monkeypatch.setattr(skill_registry, "version", lambda _: item["requires_fintessera"])
    install(root, name, tmp_path, item["sha256"], item["bundle_version"])
    marker = tmp_path / name / "extra.txt"
    marker.write_text("Keep this local file")
    with pytest.raises(LedgerError):
        remove(tmp_path, name, item["sha256"])
    assert marker.is_file()
    marker.unlink()
    remove(tmp_path, name, item["sha256"])
    assert not (tmp_path / name).exists()
