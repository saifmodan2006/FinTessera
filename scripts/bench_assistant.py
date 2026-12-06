"""Evaluate a real assistant API against synthetic prompts with explicit expected checks."""
from argparse import ArgumentParser
from contextlib import contextmanager
import json
import os
from pathlib import Path
from statistics import median
from tempfile import TemporaryDirectory
from time import perf_counter

import httpx


ROOT = Path(__file__).resolve().parents[1]


@contextmanager
def workspace_client(origin):
    if origin is None:
        from fastapi.testclient import TestClient
        from fintessera.api import create_app

        with TemporaryDirectory() as directory:
            with TestClient(create_app(f"sqlite:///{Path(directory) / 'bench.db'}", demo=True),
                            headers={"Authorization": "Bearer ledger-reader"}) as client:
                yield client
        return
    token = os.environ.get("FINTESSERA_TOKEN", "ledger-reader")
    with httpx.Client(base_url=origin, headers={"Authorization": f"Bearer {token}"}, trust_env=False,
                      timeout=65, follow_redirects=False) as client:
        yield client


def evaluate(client, scenario, provider):
    start = perf_counter()
    proposed = client.post("/assistant/runs", json={"request": scenario["request"], "provider": provider,
                           "synthetic_consent": provider != "deterministic"})
    proposed.raise_for_status()
    plan = proposed.json()
    run = plan
    if plan["status"] == "proposed":
        result = client.post("/assistant/runs/" + plan["id"] + "/execute", content=b"")
        result.raise_for_status()
        run = result.json()
    selected = sorted(step["agent"] for step in plan["steps"])
    inference = plan["inference"]
    return {"id": scenario["id"], "expected": sorted(scenario["agents"]), "selected": selected,
            "expected_status": scenario["status"], "status": run["status"],
            "passed": selected == sorted(scenario["agents"]) and run["status"] == scenario["status"]
                      and inference["provider"] == provider,
            "elapsed_ms": round((perf_counter() - start) * 1000, 2), "inference": inference}


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--origin", help="Optional URL of a dedicated synthetic API")
    parser.add_argument("--provider", default="deterministic")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    origin = httpx.URL(args.origin) if args.origin else None
    if origin and (origin.userinfo or origin.path != "/" or origin.query or origin.fragment
            or (origin.scheme != "https" and not (origin.scheme == "http" and origin.host in
                                                   ("127.0.0.1", "localhost", "::1", "host.docker.internal")))):
        parser.error("Use an HTTPS origin or the isolated local demo")
    cases = json.loads((ROOT / "fixtures/evaluation/assistant-holdout.json").read_text(encoding="utf-8"))
    with workspace_client(origin) as client:
        workspace = client.get("/workspace")
        workspace.raise_for_status()
        if not workspace.json()["synthetic"]:
            parser.error("Use a synthetic workspace")
        results = [evaluate(client, case, args.provider) for case in cases]
    summary = {"dataset": "synthetic", "requested_provider": args.provider,
               "passed": sum(item["passed"] for item in results), "total": len(results),
               "median_elapsed_ms": median(item["elapsed_ms"] for item in results),
               "provider_calls": sum(item["inference"]["model_calls"] for item in results),
               "scenarios": results}
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    print(f"{summary['passed']}/{summary['total']} assistant scenarios met expectations")
    if summary["passed"] != summary["total"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
