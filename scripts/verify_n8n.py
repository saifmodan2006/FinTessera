"""Install the packed native node and run its workflows in an isolated n8n service."""

import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

from accounting_modules_acceptance import run as verify_accounting_modules
from golden import PREP, READER, ROOT, request, wait_ready

ORIGIN = "http://127.0.0.1:18502"
IMAGE = os.environ.get("N8N_IMAGE", "n8nio/n8n:2.50.7")
EXAMPLES = ROOT / "extensions" / "n8n" / "examples"
CREDENTIAL = "FinTesseraDemoReader"


def execute(pack: Path, scratch: Path):
    settings = scratch / "n8n"
    fixtures = scratch / "fixtures"
    fixtures.mkdir(mode=0o755)
    node_install = settings / "nodes"
    node_install.mkdir(parents=True)
    # The published n8n container runs as uid 1000. This is an isolated CI directory.
    subprocess.run(["sudo", "chown", "-R", "1000:1000", str(settings)], check=True)
    base = ["docker", "run", "--rm", "--network", "host",
            "--volume", f"{settings}:/home/node/.n8n",
            "--volume", f"{fixtures}:/test:ro", "--volume", f"{pack}:/package.tgz:ro",
            "--env", "N8N_DIAGNOSTICS_ENABLED=false", "--env", "N8N_VERSION_NOTIFICATIONS_ENABLED=false",
            "--env", "N8N_COMMUNITY_PACKAGES_ENABLED=true", "--env", "N8N_UNVERIFIED_PACKAGES_ENABLED=true",
            "--env", "N8N_LOG_LEVEL=info"]
    subprocess.run([*base, "--entrypoint", "sh", "--workdir", "/home/node/.n8n/nodes", IMAGE,
                    "-ec", "npm install --omit=dev --ignore-scripts --no-fund --no-audit /package.tgz"], check=True)
    credentials = [{"id": CREDENTIAL, "name": CREDENTIAL, "type": "finTesseraApi",
                    "data": {"origin": ORIGIN, "credential": READER}}]
    credential_file = fixtures / "credentials.json"
    credential_file.write_text(json.dumps(credentials))
    subprocess.run([*base, IMAGE, "import:credentials", "--input=/test/credentials.json"], check=True)
    seen = {}
    journal = request(ORIGIN, "/journals", token=READER)[0]
    route = "/workflows/n8n-close"
    definition = {"title": "n8n close evidence", "nodes": [
        {"kind": "month_end_packet", "period_start": "2026-07-01", "period_end": "2026-07-31", "evidence": {}},
        {"kind": "human_review"},
    ]}
    request(ORIGIN, route, token=PREP, method="PUT", status=201,
            payload={"definition": definition, "expected_version": 0})
    close = request(ORIGIN, route + "/1/start", token=PREP, payload=b"", status=201)
    request(ORIGIN, "/reports/cash-flow/policies", token=PREP, method="PUT", status=201, payload={
        "expected_version": 0, "rules": {"cash_accounts": ["1000"], "account_activity": {"1100": "operating"}},
    })
    request(ORIGIN, "/planning/budgets/n8n-plan", token=PREP, method="PUT", status=201, payload={
        "expected_version": 0, "definition": {"title": "July test budget", "year_start": "2026-04-01",
        "granularity": "monthly", "lines": [{"account": "4000", "month": 4, "amount_minor": 2_000_000}]},
    })
    request(ORIGIN, f"/workflow-runs/{close['id']}/advance", token=PREP, payload={"checkpoint": 0})
    for example in sorted(EXAMPLES.glob("*.json")):
        if example.stem == "verified-accounting-modules":
            verify_accounting_modules(ORIGIN)
            [asset] = request(ORIGIN, "/assets?through=2027-03-31", token=READER)["assets"]
        workflow = json.loads(example.read_text())
        for node in workflow["nodes"]:
            if node["type"].startswith("n8n-nodes-fintessera."):
                node["credentials"] = {"finTesseraApi": {"id": CREDENTIAL, "name": CREDENTIAL}}
                if node["parameters"]["operation"] == "verify":
                    node["parameters"]["identifier"] = journal["id"]
                elif node["parameters"]["operation"] == "close":
                    node["parameters"]["identifier"] = close["id"]
                elif node["parameters"]["operation"] == "assetSchedule":
                    node["parameters"]["identifier"] = asset["id"]
        (fixtures / "workflow.json").write_text(json.dumps(workflow))
        subprocess.run([*base, IMAGE, "import:workflow", "--input=/test/workflow.json"], check=True)
        run = subprocess.run([*base, IMAGE, "execute", f"--id={workflow['id']}", "--rawOutput"],
                             text=True, stdout=subprocess.PIPE, check=True)
        # Environment warnings can precede the JSON emitted by the CLI.
        start = next((line for line, value in enumerate(run.stdout.splitlines()) if value.strip() == "{"), None)
        if start is None:
            raise AssertionError("n8n did not print a JSON execution result:\n" + run.stdout[-2000:])
        document, _ = json.JSONDecoder().raw_decode("\n".join(run.stdout.splitlines()[start:]).lstrip())
        result = document["data"]["resultData"]["runData"]
        for name in result.keys() - {"Start"}:
            seen[name] = result[name][0]["data"]["main"][0][0]["json"]
    trial = seen["Financial report"]
    assert trial["currency"] == "INR" and trial["debits"] == trial["credits"] == 5_445_000
    assert seen["Payable aging"]["direction"] == "purchase"
    assert len(seen["Exceptions"]["records"]) == 3
    assert seen["Compare supplier statement"]["statement_minor"] == 12300
    verified = seen["Verify posted journal"]
    assert verified["status"] == "verified" and verified["journal"] == journal
    assert verified["expected_digest"] == verified["observed_digest"]
    packet = seen["Get dated close package"]
    assert packet["status"] == "awaiting_review" and packet["packet"]["format"] == "fintessera.close-preparation/v2"
    assert packet["packet"]["trial_balance"]["debits"] == trial["debits"]
    cash = seen["Get direct cash flow"]
    assert cash["opening_cash_minor"] == 2_500_000 and cash["closing_cash_minor"] == 2_950_000
    assert cash["activity_minor"]["operating"] == 450_000 and cash["status"] == "reconciled"
    budget = {line["account"]: line for line in seen["Get budget variance"]["accounts"]}
    assert budget["4000"]["actual_minor"] == 1_850_000 and budget["4000"]["variance_minor"] == -150_000
    [asset] = seen["Read fixed assets"]["assets"]
    assert asset["book_value_minor"] == 9_840_000
    assert seen["Read depreciation schedule"]["projected_schedule"][0]["planned_minor"] == 2_160_000
    [item] = seen["Read inventory valuation"]["products"]
    assert item["quantity_units"] == 15 and item["stock_value_minor"] == 180_000
    assert any(row["state"] == "resolved" for row in seen["Read accounting cases"]["records"])
    stripe = seen["Read Stripe payout"]
    assert stripe["status"] == "matched" and stripe["evidence"]["bank_net_minor"] == 875_000
    print(json.dumps({"n8n_image": IMAGE, "installed_native_package": True,
                      "trial_balance_minor": trial["debits"], "verified_operations": sorted(seen)}))


def main():
    pack = Path(sys.argv[1]).resolve(strict=True)
    with TemporaryDirectory(prefix="fintessera-n8n-", ignore_cleanup_errors=True) as location:
        scratch = Path(location)
        env = os.environ | {"FINTESSERA_DEMO": "1", "FINTESSERA_DATABASE_URL": f"sqlite:///{scratch / 'demo.db'}"}
        api = subprocess.Popen([sys.executable, "-m", "uvicorn", "fintessera.api:app_factory", "--factory",
                                "--host", "127.0.0.1", "--port", "18502"], env=env)
        try:
            wait_ready(ORIGIN, attempts=60)
            assert request(ORIGIN, "/workspace", token=READER)["synthetic"]
            execute(pack, scratch)
        finally:
            api.terminate()
            api.wait(timeout=15)
            settings = scratch / "n8n"
            if settings.is_dir():
                subprocess.run(["sudo", "chown", "-R", f"{os.getuid()}:{os.getgid()}", str(settings)], check=True)


if __name__ == "__main__":
    main()
