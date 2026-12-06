from pathlib import Path

import pytest

from fintessera.ledger import LedgerError
from fintessera.tally import ledger_export


def test_file_connector_preserves_source_provenance():
    fixture = Path(__file__).parents[1] / "fixtures/tally-ledgers.xml"
    data = ledger_export(fixture, "Riverstone Studio")
    assert data["company_verification"] == "operator_supplied"
    assert len(data["sha256"]) == 64
    assert data["ledgers"][1] == {"name": "Marigold Packaging", "parent_group": "Sundry Creditors",
                                  "external_id": "DEMO-LEDGER-201"}


def test_file_connector_rejects_wrong_export(tmp_path):
    path = tmp_path / "ledger.xml"
    path.write_text("<ENVELOPE><BODY><LINEERROR>Export failed</LINEERROR></BODY></ENVELOPE>", encoding="utf-8")
    with pytest.raises(LedgerError):
        ledger_export(path, "Riverstone")
