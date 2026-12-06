"""Generate stdio settings for the local synthetic demo."""
import json
from pathlib import Path
from urllib.parse import quote


CLIENTS = ("claude-code", "claude-desktop", "cursor", "gemini-cli", "codex", "vscode")


def render(client: str, database: Path, executable: str):
    path = database.resolve().as_posix()
    env = {"FINTESSERA_DATABASE_URL": "sqlite:///" + quote(path, safe="/:"),
           "FINTESSERA_TOKEN": "ledger-reader"}
    server = {"command": executable, "args": ["mcp"], "env": env}
    if client == "codex":
        lines = ["[mcp_servers.fintessera]", "command = " + json.dumps(executable, ensure_ascii=False),
                 'args = ["mcp"]', "", "[mcp_servers.fintessera.env]"]
        return "\n".join(lines + [key + " = " + json.dumps(value) for key, value in env.items()])
    key = "mcpServers"
    if client == "vscode":
        key = "servers"
        server["type"] = "stdio"
    return json.dumps({key: {"fintessera": server}}, indent=2, ensure_ascii=False)
