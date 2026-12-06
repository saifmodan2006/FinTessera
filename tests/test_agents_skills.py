from pathlib import Path

from fintessera.skill_registry import discover
from tests.test_accounting import client, READ, url


def test_read_only_agents(client):
    assert len(client.get("/agents", headers=READ).json()) == 3
    before = client.get("/evidence", headers=READ).json()
    for name in ("audit", "financial-reporting", "bank-reconciliation"):
        response = client.post(f"/agents/{name}", headers=READ, content=b"")
        assert response.status_code == 200, response.text
        assert response.json()["model_calls"] == 0
        assert response.json()["result"]["escalate"] == (name == "bank-reconciliation")
    assert client.get("/evidence", headers=READ).json() == before


def test_portable_skill_manifest():
    root = Path(__file__).parents[1] / "skills"
    names = {record["name"] for record in discover(root)}
    assert names == {"bank-reconciliation", "journal-entry", "trial-balance", "voucher-readback-verification"}
    for name in names:
        assert (root / name / "examples" / "example.md").is_file()
        assert (root / name / "tests" / "cases.md").is_file()
