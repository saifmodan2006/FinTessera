from argparse import Namespace
import json
import sys

import pytest

from fintessera import cli, setup_check
from tests.test_accounting import client, url


def test_setup_reports_missing_sqlite_without_creating_it(tmp_path, monkeypatch, capsys):
    missing = tmp_path / "missing.db"
    monkeypatch.setenv("FINTESSERA_DATABASE_URL", f"sqlite:///{missing.as_posix()}")
    monkeypatch.setenv("FINTESSERA_TOKEN", "do-not-print-fixture")
    monkeypatch.setattr(sys, "argv", ["fintessera", "doctor", "--setup", "mcp"])
    with pytest.raises(SystemExit) as error:
        cli.main()
    assert error.value.code == 1
    output = capsys.readouterr().out
    assert "do-not-print-fixture" not in output
    report = json.loads(output)
    assert {row["check"]: row["status"] for row in report["checks"]}["database"] == "failed"
    assert not missing.exists()


def test_setup_with_seeded_database_and_stdio(client, url, monkeypatch):
    monkeypatch.setenv("FINTESSERA_DATABASE_URL", url)
    monkeypatch.setenv("FINTESSERA_TOKEN", "ledger-reader")
    monkeypatch.delenv("FINTESSERA_DISABLE_LEGACY_CREDENTIALS", raising=False)
    assert setup_check.database_ready()
    assert setup_check.mcp_ready()
    monkeypatch.setenv("FINTESSERA_TOKEN", "invalid-fixture-token")
    assert not setup_check.mcp_ready()


def test_doctor_api_probe_is_preserved(monkeypatch, capsys):
    def probe(args):
        assert isinstance(args, Namespace) and args.command == "doctor"
        return {"status": "ok"}

    monkeypatch.setattr(cli, "request", probe)
    monkeypatch.setattr(sys, "argv", ["fintessera", "doctor"])
    cli.main()
    assert json.loads(capsys.readouterr().out) == {"status": "ok"}
