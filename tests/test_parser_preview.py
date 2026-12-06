from unittest.mock import patch

from fastapi.testclient import TestClient
import pytest

from fintessera import intake, parser_service
from fintessera.ledger import LedgerError


def test_required_worker_fails_closed_without_socket(monkeypatch):
    monkeypatch.setenv("FINTESSERA_REQUIRE_ISOLATED_PARSER", "1")
    monkeypatch.delenv("FINTESSERA_PARSER_SOCKET", raising=False)
    with pytest.raises(LedgerError) as exc:
        intake.run_worker(b"%PDF-test", "application/pdf")
    assert exc.value.status == 503


def test_worker_checks_type_and_size_before_extraction():
    with TestClient(parser_service.app) as client:
        assert client.post("/extract", headers={"Content-Type": "text/html"}, content=b"<b>x").status_code == 415
        assert client.post("/extract", headers={"Content-Type": "image/png"},
                           content=b"x" * (intake.MAX_UPLOAD + 1)).status_code == 413
        with patch.object(parser_service, "run_worker", return_value={"pages": []}) as worker:
            assert client.post("/extract", headers={"Content-Type": "image/png"}, content=b"png").json() == {"pages": []}
            worker.assert_called_once_with(b"png", "image/png", local=True)
