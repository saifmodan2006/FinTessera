"""Exercise the configured public demo container through real MCP stdio."""

import asyncio
import json
from pathlib import Path
import sys

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client


async def verify(card):
    [package] = card["packages"]
    flags = []
    for argument in package["runtimeArguments"]:
        flags.append(argument["name"])
        if "value" in argument:
            flags.append(argument["value"])
    launch = StdioServerParameters(command="docker", args=["run", "--rm", "-i", *flags, package["identifier"]])
    async with stdio_client(launch) as (reader, writer):
        async with ClientSession(reader, writer) as client:
            assert (await client.initialize()).serverInfo.name == "FinTessera"
            tools = (await client.list_tools()).tools
            assert len(tools) == 23 and all(tool.annotations.readOnlyHint for tool in tools)
            assert all(tool.name != "prepare_journal_draft" for tool in tools)
            balance = await client.call_tool("get_trial_balance", {})
            assert not balance.isError and balance.structuredContent["credits"] == 5445000
            assert balance.structuredContent["debits"] == 5445000
            print("Container MCP returned 23 reader tools and the exact synthetic trial balance")


if __name__ == "__main__":
    asyncio.run(verify(json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))))
