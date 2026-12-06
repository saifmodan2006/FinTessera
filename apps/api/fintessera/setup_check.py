"""Read-only installation diagnostics for the supported setup profiles."""

import asyncio
from contextlib import closing
from importlib.metadata import PackageNotFoundError, requires, version
import os
from pathlib import Path
from shutil import which
import sqlite3
import subprocess
import sys

from anyio import fail_after
import httpx
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
from sqlalchemy import create_engine
from sqlalchemy.engine import make_url
from sqlalchemy.exc import SQLAlchemyError

from .connectors import erpnext_from_env
from .db import get_url
from .ledger import LedgerError
from .providers import configured
from .skill_registry import discover, inspect


PROFILES = ("cli", "demo", "mcp", "skills", "sdk", "workspace")


def check(profile, skills_root, erpnext, api_health):
    findings = []

    def result(name, okay, pass_message, fail_message):
        findings.append({"check": name, "status": "passed" if okay else "failed",
                         "detail": pass_message if okay else fail_message})

    if profile == "sdk":
        result("node", node_supported(), "Node.js 22 or newer is available.", "Install Node.js 22 or newer.")
        result("npm", which("npm") is not None, "npm is available.", "Install npm with Node.js.")
    else:
        result("python", (3, 12) <= sys.version_info[:2] < (3, 15), "Supported Python runtime.",
               "Use Python 3.12, 3.13 or 3.14.")
        result("dependencies", dependencies_ok(), "Pinned Python runtime packages match.",
               "Reinstall the wheel and its pinned dependencies in a clean virtual environment.")

    if profile in ("demo", "mcp"):
        database = database_ready()
        result("database", database, "An initialized database is reachable.",
               "Check the database settings or run fintessera demo in a separate synthetic database.")
        if profile == "mcp":
            result("mcp", database and mcp_ready(), "The stdio client authenticated and discovered reader tools.",
                   "Set a valid workspace reader credential and check the stdio executable and database.")
    if profile == "workspace":
        try:
            healthy = api_health().get("status") == "ok"
        except (httpx.HTTPError, LedgerError, ValueError):
            healthy = False
        result("api", healthy, "The workspace API reports healthy.", "Check the configured API origin and start the workspace.")
    if profile == "skills":
        try:
            names = [record["name"] for record in discover(skills_root)]
            for name in names:
                inspect(skills_root, name)
            valid = bool(names)
        except (LedgerError, OSError, UnicodeError):
            valid = False
        result("skills", valid, "The supplied skills directory contains valid packages.",
               "Use --skills-root to point at the built-in or unpacked skills bundle.")
    if erpnext:
        try:
            connector = erpnext_from_env()
            companies = connector.companies()
            connector.accounts()
            readable = len(companies) == 1
        except (LedgerError, httpx.HTTPError, ValueError):
            readable = False
        result("erpnext", readable, "The credential can read the configured company and posting accounts.",
               "Check ERPNext HTTPS, company scope and reader credentials.")

    return {"profile": profile, "checks": findings, "ready": all(row["status"] == "passed" for row in findings),
            "provider_configuration": ["deterministic", *(provider.id for provider in configured())]}


def tool_version(tool):
    command = which(tool)
    if command is None:
        return None
    try:
        return subprocess.run([command, "--version"], check=True, capture_output=True, text=True,
                              timeout=5).stdout.strip().lstrip("v")
    except (subprocess.SubprocessError, OSError):
        return None


def node_supported():
    major, _, _ = (tool_version("node") or "").partition(".")
    return major.isdecimal() and int(major) >= 22


def dependencies_ok():
    try:
        for requirement in requires("fintessera") or ():
            package, pin = requirement.split("==", 1)
            if version(package.split("[", 1)[0]) != pin:
                return False
        return True
    except (ValueError, PackageNotFoundError):
        return False


def database_ready():
    engine = None
    try:
        url = make_url(get_url())
        if url.get_backend_name() == "sqlite":
            if not url.database or url.database == ":memory:" or url.query:
                return False
            source = Path(url.database).resolve().as_uri() + "?mode=ro"
            with closing(sqlite3.connect(source, uri=True, timeout=3)) as db:
                return db.execute("SELECT id FROM workspaces LIMIT 1").fetchone() is not None
        elif url.get_backend_name() == "postgresql":
            engine = create_engine(url, connect_args={"connect_timeout": 3})
            with engine.connect() as db:
                db.exec_driver_sql("SET TRANSACTION READ ONLY")
                db.exec_driver_sql("SET LOCAL statement_timeout = '3s'")
                return db.exec_driver_sql("SELECT id FROM workspaces LIMIT 1").first() is not None
        else:
            return False
    except (sqlite3.Error, SQLAlchemyError, OSError, ImportError, ValueError):
        return False
    finally:
        if engine is not None:
            engine.dispose()


def mcp_ready():
    if not os.environ.get("FINTESSERA_TOKEN"):
        return False

    async def probe():
        env = {key: os.environ[key] for key in ("FINTESSERA_TOKEN", "FINTESSERA_DISABLE_LEGACY_CREDENTIALS")
               if key in os.environ}
        env["FINTESSERA_DATABASE_URL"] = get_url()
        env["PYTHONPATH"] = str(Path(__file__).resolve().parents[1])
        params = StdioServerParameters(command=sys.executable, args=["-m", "fintessera", "mcp"], env=env)
        with open(os.devnull, "w") as stderr, fail_after(15):
            async with stdio_client(params, errlog=stderr) as (reader, writer):
                async with ClientSession(reader, writer) as client:
                    await client.initialize()
                    tools = (await client.list_tools()).tools
                    return bool(tools) and all(tool.annotations and tool.annotations.readOnlyHint for tool in tools)

    try:
        return asyncio.run(probe())
    except (ExceptionGroup, OSError, TimeoutError):
        return False
