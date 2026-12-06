"""Run a synthetic end-to-end acceptance scenario in an isolated Compose project."""

from argparse import ArgumentParser
from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
import subprocess
import time
from urllib.error import HTTPError
from urllib.request import Request, urlopen
from uuid import uuid4


ROOT = Path(__file__).resolve().parents[1]
PREP = "paper-and-ink"
APPROVER = "second-pair-of-eyes"
READER = "ledger-reader"
OTHER = "another-workspace"


def request(base, path, *, token=None, payload=None, content_type="application/json", status=200):
    headers = {"Content-Type": content_type}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    if payload is not None and not isinstance(payload, bytes):
        payload = json.dumps(payload).encode()
    req = Request(f"{base}{path}", data=payload, headers=headers)
    try:
        result = urlopen(req, timeout=15)
    except HTTPError as exc:
        result = exc
    with result:
        body = result.read()
        if result.code != status:
            raise AssertionError(f"{path}: expected HTTP {status}, got {result.code}: {body[:300]!r}")
        return json.loads(body) if result.headers.get_content_type() == "application/json" else body


def wait_ready(base):
    for _ in range(30):
        try:
            if request(base, "/health")["status"] == "ok":
                return
        except (OSError, AssertionError):
            time.sleep(1)
    raise RuntimeError("API did not become healthy")


def scenario(api, web, compose):
    assert b"FinTessera" in request(web, "/workspace?demo=1")
    assert request(web, "/api/books/workspace", token=PREP)["synthetic"]
    original = request(api, "/reports", token=READER)
    assert original["debits"] == original["credits"] == 5_445_000
    content = (ROOT / "fixtures/purchase-invoice.json").read_bytes()
    route = "/documents/invoice"
    run = request(api, route, payload=content, token=PREP, status=201)
    assert run["evidence"]["fields"]["party"] == "Marigold Packaging"
    request(api, route, payload=content, token=PREP, status=409)
    statement = request(api, "/bank/import", token=PREP, status=201, content_type="text/csv",
                        payload=(ROOT / "fixtures/bank.csv").read_bytes())
    assert (statement["inserted"], statement["duplicates"]) == (1, 1)
    bank = {row["reference"]: row for row in request(api, "/bank", token=READER)}
    assert bank["bank-018"]["status"] == bank["bank-031"]["status"] == "Unmatched"
    [candidate] = bank["bank-017"]["suggestions"]
    assert request(api, "/bank/bank-017/match", token=APPROVER,
                   payload={"journal_id": candidate["journal_id"]})["status"] == "Matched"
    preview = request(api, "/simulate", token=PREP, payload=run["proposal"])
    assert preview["debits"] == preview["credits"] == 125045
    assert preview["changes"]["liability"] == 125045
    assert request(api, "/reports", token=READER) == original
    run_path = f"/runs/{run['id']}"
    request(api, run_path + "/approve", token=PREP, payload={"digest": run["digest"]}, status=403)
    approval = request(api, run_path + "/approve", token=APPROVER, payload={"digest": run["digest"]})
    compose("restart", "api")
    wait_ready(api)
    request(api, run_path + "/execute", token=APPROVER, payload={"token": "z"*43}, status=403)
    assert request(api, run_path, token=READER)["status"] == "approved"

    def execute():
        try:
            return request(api, run_path + "/execute", token=APPROVER, payload={"token": approval["token"]})
        except AssertionError as exc:
            if "got 409:" not in str(exc):
                raise
            return None

    with ThreadPoolExecutor(max_workers=2) as work:
        results = [result for result in work.map(lambda _: execute(), range(2)) if result is not None]
    [posted] = results
    journal_path = f"/journals/{posted['journal']['id']}/verification"
    evidence = request(api, journal_path, token=READER)
    assert evidence["status"] == "verified" and posted == evidence
    request(api, journal_path, token=OTHER, status=404)
    request(api, run_path, token=OTHER, status=404)
    assert request(api, "/journals", token=OTHER) == []
    totals = request(api, "/reports", token=READER)
    assert totals["debits"] == totals["credits"] == 5_570_045
    assert totals["asset"] == 4_350_000
    assert totals["liability"] == 770_045
    assert totals["profit"] == 1_079_955
    assert totals["asset"] == totals["equity"] + totals["liability"] + totals["profit"]
    return {"synthetic": True, "status": "passed", "currency": "INR", "amount_unit": "paise",
            "bank": statement, "verification": evidence, "reports": totals,
            "controls": ["duplicate source", "tenant isolation", "approval identity", "forged token rejection",
                         "two simultaneous posting requests", "restart after approval", "independent readback"]}


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--api-port", type=int, default=18088)
    parser.add_argument("--web-port", type=int, default=13017)
    parser.add_argument("--output", type=Path, default=ROOT / "dist" / "golden-verification.json")
    args = parser.parse_args()
    project = f"fintessera-golden-{uuid4().hex[:8]}"
    env = {**os.environ, "FINTESSERA_API_PORT": str(args.api_port), "FINTESSERA_WEB_PORT": str(args.web_port)}
    api, web = (f"http://127.0.0.1:{port}" for port in (args.api_port, args.web_port))

    def compose(*parts):
        subprocess.run(["docker", "compose", "-p", project, *parts], cwd=ROOT, env=env, check=True)

    started = time.perf_counter()
    try:
        compose("up", "-d", "--build", "--wait")
        result = scenario(api, web, compose)
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
        print(f"Acceptance passed in {time.perf_counter() - started:.2f}s. Evidence: {args.output}")
    finally:
        # The random project owns only the temporary synthetic volume created above.
        compose("down", "-v", "--rmi", "local")


if __name__ == "__main__":
    main()
