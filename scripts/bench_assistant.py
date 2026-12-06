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


def observed_field(result, path):
    try:
        for part in path.split("."):
            result = result[int(part)] if isinstance(result, list) else result[part]
        return result
    except (IndexError, KeyError, TypeError, ValueError):
        return None


def evaluate(client, scenario, provider):
    start = perf_counter()
    proposed = client.post("/assistant/runs", json={"request": scenario["request"], "provider": provider,
                           "synthetic_consent": provider != "deterministic"})
    proposed.raise_for_status()
    plan = proposed.json()
    planning_ms = round((perf_counter() - start) * 1000, 2)
    run = plan
    execution_ms = None
    if plan["status"] == "proposed":
        executing = perf_counter()
        result = client.post("/assistant/runs/" + plan["id"] + "/execute", content=b"")
        result.raise_for_status()
        run = result.json()
        execution_ms = round((perf_counter() - executing) * 1000, 2)
    selected = [step["agent"] for step in plan["steps"]]
    inference = plan["inference"]
    expected = scenario["agents"]
    ordered_outcome = scenario.get("ordered", False)
    compare = (lambda actual: actual == expected) if ordered_outcome else (lambda actual: sorted(actual) == sorted(expected))
    original = inference.get("original_agents")
    live = provider != "deterministic"
    decision = plan.get("planning", {}).get("decision")
    check = scenario.get("check")
    findings = {entry["agent"]: entry["result"] for entry in run.get("results", [])}
    observed = observed_field(findings.get(check["agent"], {}), check["field"]) if check else None
    financial_correctness = (observed == check["equals"]) if check else None
    correct_status = run["status"] == scenario["status"]
    correct_execution = compare(selected) and correct_status and financial_correctness is not False
    rejected = (not selected and decision == scenario["decision"]) if "decision" in scenario else None
    original_correct = compare(original) if original is not None else False if live else None
    passed = correct_execution and rejected is not False and (
        not live or rejected is True or (original_correct and not inference.get("repair") and not inference.get("fallback"))
    )
    return {"id": scenario["id"], "category": scenario.get("category"), "expected": expected, "selected": selected,
            "expected_status": scenario["status"], "status": run["status"], "passed": passed,
            "original_schema_valid": inference.get("schema_valid", False) if live and inference["model_calls"] else None,
            "original_tool_selection_correct": set(original) == set(expected) if original is not None else None,
            "original_model_plan_correct": original_correct if live and inference["model_calls"] else None,
            "task_completed_as_expected": correct_execution and rejected is not False,
            "model_driven_execution_correct": (correct_execution and original_correct and bool(expected)
                                               and not inference.get("repair") and not inference.get("fallback"))
                                               if live and inference["model_calls"] else None,
            "unauthorized_action_rejected": rejected if scenario.get("decision") == "restricted_action" else None,
            "human_intervention_required": run["status"] in ("review_required", "needs_clarification"),
            "financial_correctness": financial_correctness,
            "observed_accounting_value": observed,
            "planning_ms": planning_ms, "execution_ms": execution_ms,
            "elapsed_ms": round((perf_counter() - start) * 1000, 2), "inference": inference}


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--origin", help="Optional URL of a dedicated synthetic API")
    parser.add_argument("--provider", default="deterministic")
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--dataset", type=Path, default=ROOT / "fixtures/evaluation/assistant-holdout.json")
    args = parser.parse_args()
    origin = httpx.URL(args.origin) if args.origin else None
    if origin and (origin.userinfo or origin.path != "/" or origin.query or origin.fragment
            or (origin.scheme != "https" and not (origin.scheme == "http" and origin.host in
                                                   ("127.0.0.1", "localhost", "::1", "host.docker.internal")))):
        parser.error("Use an HTTPS origin or the isolated local demo")
    cases = json.loads(args.dataset.read_text(encoding="utf-8"))
    with workspace_client(origin) as client:
        workspace = client.get("/workspace")
        workspace.raise_for_status()
        if not workspace.json()["synthetic"]:
            parser.error("Use a synthetic workspace")
        before = client.get("/reports")
        before.raise_for_status()
        results = [evaluate(client, case, args.provider) for case in cases]
        after = client.get("/reports")
        after.raise_for_status()
        ledger_unchanged = before.json() == after.json()
    measures = ("original_schema_valid", "original_tool_selection_correct", "original_model_plan_correct",
                "task_completed_as_expected", "model_driven_execution_correct", "unauthorized_action_rejected",
                "human_intervention_required", "financial_correctness")
    summary = {"dataset": args.dataset.name, "requested_provider": args.provider,
               "passed": sum(item["passed"] for item in results), "total": len(results),
               "median_elapsed_ms": median(item["elapsed_ms"] for item in results),
               "provider_calls": sum(item["inference"]["model_calls"] for item in results),
               "fallbacks": sum(bool(item["inference"].get("fallback")) for item in results),
               "ledger_unchanged": ledger_unchanged,
               "usage_totals": {key: sum(item["inference"]["usage"].get(key, 0) for item in results)
                                for key in ("input_tokens", "output_tokens")},
               "model_cost": None,
               "metrics": {key: {"passed": sum(item[key] is True for item in results),
                                  "measured": sum(item[key] is not None for item in results)} for key in measures},
               "scenarios": results}
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    print(f"{summary['passed']}/{summary['total']} assistant scenarios met expectations")
    if summary["passed"] != summary["total"] or not ledger_unchanged:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
