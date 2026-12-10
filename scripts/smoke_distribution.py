"""Verify a release wheel in an already activated, clean Python environment."""
import argparse
import asyncio
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client


async def check_gateway(url):
    command = StdioServerParameters(
        command=sys.executable, args=["-m", "fintessera", "mcp"],
        env={"FINTESSERA_DATABASE_URL": url, "FINTESSERA_TOKEN": "ledger-reader"},
    )
    async with stdio_client(command) as (reader, writer):
        async with ClientSession(reader, writer) as client:
            await client.initialize()
            tools = (await client.list_tools()).tools
            assert len(tools) == 25 and all(tool.annotations.readOnlyHint for tool in tools)
            report = await client.call_tool("get_trial_balance", {})
            assert not report.isError
            balances = report.structuredContent
            assert balances["debits"] == balances["credits"] == 5_445_000


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--skills", type=Path, required=True, help="Path to the unpacked skills directory")
    args = parser.parse_args()
    from fintessera.skill_registry import inspect

    with TemporaryDirectory(prefix="fintessera-distribution-") as scratch:
        target = Path(scratch)
        url = "sqlite:///" + (target / "books.db").as_posix()
        env = {**os.environ, "FINTESSERA_DATABASE_URL": url}

        def cli(*args):
            subprocess.run([sys.executable, "-m", "fintessera", *args], env=env, check=True)

        cli("demo")
        cli("skills", "validate", "--root", str(args.skills))
        skill = inspect(args.skills, "trial-balance")
        install = str(target / "installed")
        cli("skills", "install", "trial-balance", "--root", str(args.skills), "--target", install,
            "--version", skill["bundle_version"], "--sha256", skill["sha256"])
        cli("skills", "remove", "trial-balance", "--target", install, "--sha256", skill["sha256"])
        asyncio.run(check_gateway(url))
    print("Distribution smoke passed: clean CLI, skill round-trip, MCP initialization and exact trial balance")


if __name__ == "__main__":
    main()
