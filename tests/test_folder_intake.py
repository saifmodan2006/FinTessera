from pathlib import Path

import pytest

from fintessera.folder_intake import collect
from fintessera.ledger import LedgerError
from tests.test_accounting import OTHER, PREP, READ, client, url

FIXTURE = Path(__file__).parents[1] / "fixtures" / "invoice-layout.pdf"


def test_explicit_folder_collection_is_incremental_and_tenant_scoped(client, tmp_path):
    root = tmp_path / "collection"
    root.mkdir()
    (root / "01-invoice.pdf").write_bytes(FIXTURE.read_bytes())
    (root / "02-duplicate.pdf").write_bytes(FIXTURE.read_bytes())
    (root / "03-invalid.pdf").write_bytes(b"unused plain text")
    nested = root / "subdirectory"
    nested.mkdir()
    (nested / "04-not-collected.pdf").write_bytes(FIXTURE.read_bytes())
    client.headers.update(READ)
    with pytest.raises(LedgerError, match="requires a preparer"):
        collect(client, root, 1)
    client.headers.update(PREP)
    first = collect(client, root, 1)["files"]
    assert [row["status"] for row in first] == ["collected", "already_collected", "invalid_file"]
    assert first[0]["review_id"] == first[1]["review_id"]
    after = client.get("/evidence", headers=READ).json()
    second = collect(client, root, 1)["files"]
    assert [row["status"] for row in second] == ["already_collected", "already_collected", "invalid_file"]
    assert client.get("/evidence", headers=READ).json() == after
    lookup = "/documents/reviews/by-fingerprint?sha256=" + first[0]["sha256"]
    assert client.get(lookup, headers=OTHER).status_code == 404
    assert len(client.get("/documents/reviews", headers=READ).json()) == 1
