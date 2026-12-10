import argparse
from datetime import date
from getpass import getpass
import json
import os
from pathlib import Path
from secrets import token_urlsafe
import sys

import httpx
import uvicorn

from .access import AccountInput, MEMBER_ROLES, Principal, administer
from . import accounting_calendar, client_config, invitations, oidc, organizations
from .db import database, migrate
from .demo import seed
from .ledger import LedgerError, audit, lock_workspace, token_hash
from .models import Account, Identity, Period, Workspace
from .setup_check import PROFILES


def main():
    parser = argparse.ArgumentParser(prog="fintessera", description="FinTessera accounting workspace")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("demo", help="Initialize a synthetic workspace in the configured database")
    skills = commands.add_parser("skills", help="Validate original portable skill manifests")
    skills.add_argument("action", choices=["list", "validate", "inspect", "install", "remove"])
    skills.add_argument("name", nargs="?")
    skills.add_argument("--target", type=Path)
    skills.add_argument("--sha256", help="Require a reviewed skill fingerprint during installation")
    skills.add_argument("--version", help="Require the matching FinTessera version")
    skills.add_argument("--root", type=Path, default=Path("skills"))
    reviewed = commands.add_parser("reviewed-skill", help="Inspect or import the pinned external accounting reference")
    reviewed.add_argument("--name", choices=("invoice-aging", "vendor-statement-reconciliation"), default="invoice-aging")
    reviewed.add_argument("--source", type=Path, help="Read a local copy of the two pinned files instead of downloading them")
    reviewed.add_argument("--review-dir", type=Path, help="Copy the reference to a documentation review directory")
    commands.add_parser("agents", help="List available deterministic agents")
    agent = commands.add_parser("agent", help="Run an agent against the authenticated workspace")
    agent.add_argument("name")
    assistant = commands.add_parser("assistant", help="Plan or execute workspace accounting checks")
    assistant.add_argument("action", choices=["providers", "history", "plan", "show", "execute"])
    assistant.add_argument("value", nargs="?")
    assistant.add_argument("--provider", default="deterministic")
    assistant.add_argument("--consent-to-share-synthetic-prompt", action="store_true")
    doctor = commands.add_parser("doctor", help="Check the API or guide installation for a setup profile")
    doctor.add_argument("--setup", choices=PROFILES, help="Run read-only checks for the selected profile")
    doctor.add_argument("--skills-root", type=Path, default=Path("skills"))
    doctor.add_argument("--check-erpnext", action="store_true", help="Probe the configured ERPNext reader")
    commands.add_parser("reports", help="Read the trial balance and statements")
    assets = commands.add_parser("fixed-assets", help="Read the asset register or a dated depreciation schedule")
    assets.add_argument("--through", type=date.fromisoformat, required=True)
    assets.add_argument("--asset-id", type=valid_uuid)
    inventory = commands.add_parser("inventory-valuation", help="Read dated stock and ledger reconciliation")
    inventory.add_argument("--through", type=date.fromisoformat, required=True)
    inventory.add_argument("--sku")
    cash_flow = commands.add_parser("cash-flow", help="Read the direct-method cash flow statement")
    cash_flow.add_argument("--start", type=date.fromisoformat, required=True)
    cash_flow.add_argument("--end", type=date.fromisoformat, required=True)
    cash_flow.add_argument("--policy-version", type=int)
    commands.add_parser("invoices", help="Read posted invoice balances")
    commands.add_parser("workflows", help="List saved workflow versions")
    commands.add_parser("exceptions", help="List open items for human review")
    intake_folder = commands.add_parser("collect-local-documents", help="Collect documents from one authorized local folder")
    intake_folder.add_argument("folder", type=Path)
    intake_folder.add_argument("--limit", type=int, choices=range(1, 101), metavar="1–100", default=25)
    migration = commands.add_parser("verify-migration", help="Compare two local normalized accounting exports")
    migration.add_argument("source", type=Path)
    migration.add_argument("target", type=Path)
    migration.add_argument("--config", type=Path, help="Read reviewed account mappings and minor-unit tolerances")
    commands.add_parser("runs", help="List recent accounting runs")
    tally = commands.add_parser("tally-ledgers", help="Read a local TallyPrime ledger-master export")
    tally.add_argument("file", type=Path)
    tally.add_argument("--company", required=True)
    commands.add_parser("erpnext-companies", help="Discover the configured ERPNext company")
    for command, purpose in (("invoices", "submitted INR sales invoices"), ("accounts", "active posting accounts"),
                             ("ledger", "general ledger entries")):
        page = commands.add_parser(f"erpnext-{command}", help=f"Read a page of ERPNext {purpose}")
        page.add_argument("--offset", type=int, default=0)
        page.add_argument("--limit", type=int, default=100)
    erp_readback = commands.add_parser("erpnext-verify-invoice", help="Read a submitted ERPNext invoice by exact external ID")
    erp_readback.add_argument("external_id")
    erp_harness = commands.add_parser("erpnext-verify-synthetic", help="Verify a populated synthetic company against an expected manifest")
    erp_harness.add_argument("manifest", type=Path)
    erp_harness.add_argument("--page-size", type=int, choices=range(1, 101), metavar="1–100", default=20)
    commands.add_parser("mcp", help="Start the read-only MCP server over stdio")
    mcp_http = commands.add_parser("mcp-http", help="Start read-only Streamable HTTP on loopback")
    mcp_http.add_argument("--port", type=int, choices=range(1024, 65536), metavar="1024–65535", default=8089)
    mcp_remote = commands.add_parser("mcp-remote", help="Start read-only OAuth-protected Streamable HTTP over TLS")
    mcp_remote.add_argument("--host", default="127.0.0.1")
    mcp_remote.add_argument("--port", type=int, choices=range(1024, 65536), metavar="1024–65535", default=8090)
    mcp_remote.add_argument("--certfile", type=Path, required=True)
    mcp_remote.add_argument("--keyfile", type=Path, required=True)
    mcp_config = commands.add_parser("mcp-config", help="Print a synthetic-demo client configuration")
    mcp_config.add_argument("client", choices=client_config.CLIENTS)
    mcp_config.add_argument("--database", type=Path, default=Path("fintessera.db"))
    mcp_config.add_argument("--executable", default="fintessera")
    init = commands.add_parser("init", help="Initialize a private INR workspace and print its credentials")
    init.add_argument("name")
    init.add_argument("--start", type=date.fromisoformat, required=True)
    init.add_argument("--end", type=date.fromisoformat, required=True)
    init.add_argument("--managed", action="store_true", help="Create a workspace for managed members without legacy tokens")
    init.add_argument("--organization", type=valid_uuid, help="Open a new managed company in this organization")
    organization = commands.add_parser("organization", help="Manage organizations as the local database operator")
    organization_commands = organization.add_subparsers(dest="operation", required=True)
    organization_commands.add_parser("create").add_argument("name")
    organization_commands.add_parser("history").add_argument("organization", type=valid_uuid)
    zone = organization_commands.add_parser("timezone")
    zone.add_argument("organization", type=valid_uuid)
    zone.add_argument("timezone")
    calendar = commands.add_parser("company-calendar", help="Set a company timezone and optional reporting window")
    calendar.add_argument("workspace", type=valid_uuid)
    calendar.add_argument("--timezone", help="IANA timezone. Omit to inherit the organization timezone.")
    calendar.add_argument("--start", type=date.fromisoformat)
    calendar.add_argument("--end", type=date.fromisoformat)
    for operation in ("grant-read", "revoke-read"):
        grant = organization_commands.add_parser(operation)
        grant.add_argument("home", type=valid_uuid)
        grant.add_argument("username")
        grant.add_argument("company", type=valid_uuid)
    for operation in ("delegate-admin", "revoke-admin"):
        delegate = organization_commands.add_parser(operation)
        delegate.add_argument("home", type=valid_uuid)
        delegate.add_argument("username")
    member = commands.add_parser("member", help="Manage members as the local database operator")
    member.add_argument("operation", choices=["enroll", "reset", "disable", "revoke", "api", "draft-api"])
    member.add_argument("workspace", type=valid_uuid)
    member.add_argument("username")
    member.add_argument("--role", choices=MEMBER_ROLES, default="reviewer")
    member.add_argument("--days", type=int, default=30, help="Read-only API credential lifetime")
    invitation = commands.add_parser("invitation", help="Issue or revoke a company invitation as the database operator")
    invitation.add_argument("operation", choices=["issue", "revoke"])
    invitation.add_argument("workspace", type=valid_uuid)
    invitation.add_argument("username")
    invitation.add_argument("--role", choices=MEMBER_ROLES, default="reviewer")
    identity_provider = commands.add_parser("oidc-binding", help="Bind a configured OIDC subject to a company member")
    identity_provider.add_argument("operation", choices=["link", "revoke"])
    identity_provider.add_argument("workspace", type=valid_uuid)
    identity_provider.add_argument("username")
    identity_provider.add_argument("subject")
    simulate = commands.add_parser("simulate", help="Simulate a journal proposal JSON file")
    simulate.add_argument("file", type=Path)
    verify = commands.add_parser("verify", help="Compare a posted journal with its approved proposal")
    verify.add_argument("journal_id", type=valid_uuid)
    evidence = commands.add_parser("evidence", help="Export a posted journal evidence graph")
    evidence.add_argument("journal_id", type=valid_uuid)
    serve = commands.add_parser("serve", help="Start the application API")
    serve.add_argument("--host", default="127.0.0.1")
    serve.add_argument("--port", type=int, default=8088)
    args = parser.parse_args()
    try:
        if args.command == "verify-migration":
            from .migration_verify import Comparison, compare, read_export, read_limited

            try:
                options = json.loads(read_limited(args.config)) if args.config else {}
                if not isinstance(options, dict) or set(options) - {"account_mapping", "tolerance_minor"}:
                    raise ValueError("Invalid migration options")
                comparison = Comparison(source=read_export(args.source), target=read_export(args.target), **options)
            except (ValueError, RecursionError) as exc:
                raise LedgerError("The migration export or its configuration is invalid") from exc
            result = compare(comparison)
            print(json.dumps(result, indent=2))
            raise SystemExit(2 if result["status"] == "differences" else 0)
        if args.command == "reviewed-skill":
            from .reviewed_skills import import_reference

            print(json.dumps(import_reference(args.source, args.review_dir, args.name), indent=2))
            return
        if args.command == "doctor" and args.setup:
            from .setup_check import check

            results = check(args.setup, args.skills_root, args.check_erpnext, lambda: request(args))
            print(json.dumps(results, indent=2))
            if not results["ready"]:
                raise SystemExit(1)
            return
        if args.command == "skills":
            from .skill_registry import discover, inspect, install, remove
            if args.action == "inspect":
                if not args.name:
                    raise LedgerError("Skill inspection requires a name")
                print(json.dumps(inspect(args.root, args.name), indent=2))
                return
            if args.action == "install":
                if not args.name or not args.target:
                    raise LedgerError("Skill installation requires a name and --target")
                print(json.dumps(install(args.root, args.name, args.target, args.sha256, args.version), indent=2))
                return
            if args.action == "remove":
                if not args.name or not args.target or not args.sha256:
                    raise LedgerError("Skill removal requires a name, --target and its reviewed --sha256")
                print(json.dumps(remove(args.target, args.name, args.sha256), indent=2))
                return
            records = discover(args.root)
            if args.action == "validate":
                for record in records:
                    inspect(args.root, record["name"])
            print(json.dumps(records if args.action == "list" else {"valid": len(records)}, indent=2))
            return
        if args.command == "serve":
            uvicorn.run("fintessera.api:app_factory", factory=True, host=args.host, port=args.port)
            return
        if args.command == "tally-ledgers":
            from .tally import ledger_export
            print(json.dumps(ledger_export(args.file, args.company), indent=2))
            return
        if args.command == "erpnext-verify-synthetic":
            from .connectors import erpnext_from_env
            from .erpnext_verify import ExpectedCompany, verify

            try:
                with args.manifest.open("rb") as stream:
                    raw = stream.read(32769)
                if len(raw) > 32768:
                    raise ValueError("Manifest exceeds 32 KiB")
                expected = ExpectedCompany.model_validate_json(raw)
            except ValueError as exc:
                raise LedgerError("Supply a valid synthetic ERPNext verification manifest") from exc
            print(json.dumps(verify(erpnext_from_env(), expected, page_size=args.page_size), indent=2))
            return
        if args.command in ("erpnext-invoices", "erpnext-companies", "erpnext-accounts",
                            "erpnext-ledger", "erpnext-verify-invoice"):
            from .connectors import erpnext_from_env
            connector = erpnext_from_env()
            if args.command == "erpnext-verify-invoice":
                print(connector.invoice_readback(args.external_id).model_dump_json(indent=2))
                return
            read = {"erpnext-invoices": connector.invoices, "erpnext-companies": connector.companies,
                    "erpnext-accounts": connector.accounts, "erpnext-ledger": connector.general_ledger}[args.command]
            rows = read() if args.command == "erpnext-companies" else read(offset=args.offset, limit=args.limit)
            print(json.dumps([item.model_dump(mode="json") for item in rows], indent=2))
            return
        if args.command == "mcp":
            from .gateway import main as run_gateway
            run_gateway()
            return
        if args.command == "mcp-http":
            from .http_gateway import http_app

            uvicorn.run(http_app(args.port), host="127.0.0.1", port=args.port, proxy_headers=False)
            return
        if args.command == "mcp-remote":
            from .remote_mcp import OAuthResource, remote_app

            uvicorn.run(remote_app(OAuthResource.from_environment()), host=args.host, port=args.port,
                        ssl_certfile=str(args.certfile), ssl_keyfile=str(args.keyfile),
                        proxy_headers=False, access_log=False)
            return
        if args.command == "mcp-config":
            print(client_config.render(args.client, args.database, args.executable))
            return
        if args.command == "member":
            account = None
            if args.operation in ("enroll", "reset"):
                try:
                    account = AccountInput(username=args.username, password=getpass("New member password: "))
                except ValueError:
                    raise LedgerError("Use a lowercase username and a password of 12 to 128 characters") from None
            engine, sessions = database()
            migrate(engine)
            with sessions.begin() as db:
                result = administer(db, args.workspace, args.username, operation=args.operation,
                                    account=account, role=args.role, days=args.days)
        elif args.command in ("init", "demo", "organization", "invitation", "oidc-binding", "company-calendar"):
            engine, sessions = database()
            migrate(engine)
            with sessions.begin() as db:
                if args.command == "demo":
                    seed(db)
                    result = {"workspace": "riverstone", "synthetic": True}
                elif args.command == "init":
                    result = provision(db, args)
                elif args.command == "invitation":
                    result = invitations.manage(db, args.workspace, args.username, role=args.role,
                                                revoke=args.operation == "revoke")
                elif args.command == "oidc-binding":
                    provider = oidc.Provider.from_environment()
                    if provider is None:
                        raise LedgerError("Configure OIDC before managing its bindings")
                    result = oidc.manage(db, provider, args.workspace, args.username, args.subject,
                                         revoke=args.operation == "revoke")
                elif args.command == "company-calendar":
                    result = accounting_calendar.configure_company(db, args.workspace, args.timezone, args.start, args.end)
                elif args.operation == "create":
                    row = organizations.create(db, args.name)
                    result = {"organization": row.id, "name": row.name}
                elif args.operation == "history":
                    result = organizations.history(db, args.organization)
                elif args.operation == "timezone":
                    result = organizations.configure_timezone(db, args.organization, args.timezone)
                elif args.operation in ("delegate-admin", "revoke-admin"):
                    result = organizations.delegate(db, args.home, args.username, enable=args.operation == "delegate-admin")
                else:
                    result = organizations.change_read_grant(db, args.home, args.username, args.company,
                                                             enable=args.operation == "grant-read")
        else:
            result = request(args)
        print(json.dumps(result, indent=2))
    except (httpx.HTTPError, LedgerError, OSError, RuntimeError) as exc:
        if isinstance(exc, httpx.HTTPStatusError):
            print(f"API returned HTTP {exc.response.status_code}", file=sys.stderr)
        else:
            print(str(exc), file=sys.stderr)
        raise SystemExit(1) from None


def valid_uuid(value):
    from uuid import UUID
    try:
        return str(UUID(value))
    except ValueError:
        raise argparse.ArgumentTypeError("expected a journal UUID") from None


def provision(db, args):
    from uuid import uuid4

    if not 1 <= len(args.name.strip()) <= 120 or args.start > args.end:
        raise LedgerError("Provide a workspace name and a valid open date range")
    tenant = str(uuid4())
    organization_id = getattr(args, "organization", None)
    if organization_id:
        if not getattr(args, "managed", False):
            raise LedgerError("Add --managed when onboarding a company into an existing organization")
        organizations.require_organization(db, organization_id)
    else:
        organization_id = organizations.create(db, args.name, identifier=tenant).id
    db.add(Workspace(id=tenant, name=args.name.strip(), currency="INR", synthetic=False))
    db.flush()
    db.add(organizations.Company(tenant=tenant, organization=organization_id))
    operator = Principal(tenant, "local-database-operator", "reader", "", "operator", "administrator")
    audit(db, operator, lock_workspace(db, tenant), "company_onboarded", tenant, organization=organization_id)
    db.add(Period(tenant=tenant, start=args.start, end=args.end, locked=False))
    db.add_all(Account(tenant=tenant, code=code, name=name, kind=kind) for code, name, kind in (
        ("1000", "Operating bank", "asset"), ("1100", "Trade receivables", "asset"),
        ("2000", "Trade payables", "liability"), ("3000", "Owner capital", "equity"),
        ("4000", "Sales revenue", "revenue"), ("5000", "Operating expenses", "expense")))
    if getattr(args, "managed", False):
        return {"workspace": tenant, "mode": "managed", "organization": organization_id}
    tokens = {role: token_urlsafe(32) for role in ("preparer", "approver", "reader")}
    db.add_all(Identity(tenant=tenant, name=role, role=role, token_hash=token_hash(token))
               for role, token in tokens.items())
    return {"workspace": tenant, "credentials": tokens}


def request(args):
    api = os.environ.get("FINTESSERA_API", "http://127.0.0.1:8088").rstrip("/")
    parsed = httpx.URL(api)
    if (parsed.userinfo or not parsed.host or parsed.query or parsed.fragment or parsed.path != "/"
            or (parsed.scheme != "https" and not (parsed.scheme == "http"
                    and parsed.host in ("localhost", "127.0.0.1", "::1")))):
        raise LedgerError("The API origin must use HTTPS or loopback HTTP")
    headers = {}
    if args.command != "doctor":
        token = os.environ.get("FINTESSERA_TOKEN")
        if not token:
            raise LedgerError("Set FINTESSERA_TOKEN to a workspace credential")
        headers["Authorization"] = f"Bearer {token}"
    routes = {"doctor": "/health", "reports": "/reports", "runs": "/runs", "agents": "/agents",
              "invoices": "/invoices", "workflows": "/workflows", "exceptions": "/exceptions"}
    timeout = 65 if args.command == "assistant" and args.action == "plan" else 25 if args.command == "collect-local-documents" else 10
    with httpx.Client(base_url=api, headers=headers, timeout=timeout, trust_env=False) as client:
        if args.command == "inventory-valuation":
            params = {"through": args.through.isoformat()}
            if args.sku:
                params["sku"] = args.sku
            response = client.get("/inventory", params=params)
            response.raise_for_status()
            return response.json()
        if args.command == "fixed-assets":
            path = f"/assets/{args.asset_id}/schedule" if args.asset_id else "/assets"
            response = client.get(path, params={"through": args.through.isoformat()})
            response.raise_for_status()
            return response.json()
        if args.command == "cash-flow":
            params = {"start": args.start.isoformat(), "end": args.end.isoformat()}
            if args.policy_version is not None:
                params["policy_version"] = args.policy_version
            response = client.get("/reports/cash-flow", params=params)
            response.raise_for_status()
            return response.json()
        if args.command == "collect-local-documents":
            from .folder_intake import collect
            return collect(client, args.folder, args.limit)
        if args.command == "simulate":
            with args.file.open("rb") as file:
                body = file.read(131073)
            response = client.post("/simulate", content=body, headers={"Content-Type": "application/json"})
        elif args.command == "agent":
            response = client.post(f"/agents/{args.name}", content=b"")
        elif args.command == "assistant":
            if args.action == "providers":
                response = client.get("/assistant/providers")
            elif args.action == "history":
                response = client.get("/assistant/runs")
            elif args.action == "plan":
                if not args.value:
                    raise LedgerError("Provide the task to plan")
                response = client.post("/assistant/runs", json={"request": args.value, "provider": args.provider,
                    "synthetic_consent": args.consent_to_share_synthetic_prompt})
            else:
                try:
                    path = f"/assistant/runs/{valid_uuid(args.value or '')}"
                except argparse.ArgumentTypeError as exc:
                    raise LedgerError(str(exc)) from None
                response = (client.get(path) if args.action == "show" else client.post(path + "/execute", content=b""))
        elif args.command == "evidence":
            response = client.get(f"/journals/{args.journal_id}/evidence-graph")
        elif args.command == "verify":
            response = client.get(f"/journals/{args.journal_id}/verification")
        else:
            response = client.get(routes[args.command])
        response.raise_for_status()
        return response.json()
