import json
import tomllib

import pytest

from fintessera.client_config import CLIENTS, render


@pytest.mark.parametrize("client", CLIENTS)
def test_demo_configuration_uses_shared_read_only_stdio(tmp_path, client):
    database = tmp_path / "demo books.db"
    emitted = render(client, database, "path to fintessera")
    if client == "codex":
        server = tomllib.loads(emitted)["mcp_servers"]["fintessera"]
    else:
        key = "servers" if client == "vscode" else "mcpServers"
        server = json.loads(emitted)[key]["fintessera"]
    assert server["args"] == ["mcp"]
    assert server["command"] == "path to fintessera"
    assert server["env"]["FINTESSERA_TOKEN"] == "ledger-reader"
    assert server["env"]["FINTESSERA_DATABASE_URL"].endswith("/demo%20books.db")
    assert "FINTESSERA_MCP_ALLOW_DRAFTS" not in server["env"]
