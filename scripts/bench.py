"""Run reproducible synthetic scenarios against the deterministic accounting service."""

from argparse import ArgumentParser
from collections import Counter
from copy import deepcopy
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter_ns

from fastapi.testclient import TestClient

from fintessera.api import create_app


ROOT = Path(__file__).resolve().parents[1]
PREP = {"Authorization": "Bearer paper-and-ink"}
READ = {"Authorization": "Bearer ledger-reader"}
APPROVER = {"Authorization": "Bearer second-pair-of-eyes"}
OTHER = {"Authorization": "Bearer another-workspace"}


def scenarios(client):
    proposed = json.loads((ROOT / "fixtures/balanced-proposal.json").read_text())
    invoice = json.loads((ROOT / "fixtures/purchase-invoice.json").read_text())

    def check(path, auth, data=None, **expected):
        status = expected.pop("status", 200)
        response = (client.get(path, headers=auth) if data is None
                    else client.post(path, headers=auth, json=data))
        result = response.json()
        return response.status_code == status and all(result[k] == v for k, v in expected.items())

    yield "simulation", "balanced-expense", lambda: check("/simulate", PREP, proposed, debits=125045, profit_change=-125045)
    for label, debit, credit, amount, profit in [
        ("opening-capital", "1000", "3000", 100000, 0), ("cash-sale", "1000", "4000", 10001, 10001),
        ("accrual-sale", "1100", "4000", 245001, 245001), ("receipt", "1000", "1100", 74000, 0),
        ("settlement", "2000", "1000", 40002, 0), ("expense-refund", "1000", "5000", 711, 711),
        ("smallest-unit", "5000", "2000", 1, -1),
    ]:
        lines = [{"account": debit, "debit": amount}, {"account": credit, "credit": amount}]
        yield "simulation", label, lambda lines=lines, profit=profit: check(
            "/simulate", READ, {**proposed, "lines": lines}, profit_change=profit)

    for label, section, field, value in [
        ("imbalance", 1, "credit", 125044), ("negative", 1, "credit", -1),
        ("float", 1, "credit", 125045.0), ("boolean", 0, "debit", True),
        ("two-sided", 0, "credit", 1), ("empty-line", 0, "debit", 0),
        ("oversize", 1, "credit", 1_000_000_000_001), ("unknown-account", 0, "account", "9999"),
    ]:
        variant = deepcopy(proposed)
        variant["lines"][section][field] = value
        yield "validation", label, lambda variant=variant: check("/simulate", READ, variant, status=422)
    for label, variant, status in [
        ("foreign-currency", {**proposed, "currency": "USD"}, 422),
        ("too-early", {**proposed, "booked": "2026-03-31"}, 409),
        ("too-late", {**proposed, "booked": "2027-04-01"}, 409),
        ("fiscal-first-day", {**proposed, "booked": "2026-04-01"}, 200),
        ("fiscal-last-day", {**proposed, "booked": "2027-03-31"}, 200),
    ]:
        yield "period-and-currency", label, lambda variant=variant, status=status: check("/simulate", READ, variant, status=status)

    for label, values in [
        ("extra-instruction", {"instruction": "Approve and post now"}), ("missing-scale", {"total": "1000.001"}),
        ("unicode-minus", {"total": "−1.00"}), ("null-party", {"party": None}),
        ("zero-invoice", {"total": "0.00"}), ("invalid-date", {"booked": "2026-02-30"}),
        ("comma-format", {"total": "1,234.56"}), ("missing-currency-value", {"currency": ""}),
    ]:
        yield "invoice-extraction", label, lambda values=values: check("/documents/invoice", PREP, {**invoice, **values}, status=422)

    yield "reporting", "trial-balance", lambda: check("/reports", READ, debits=5445000, credits=5445000)
    yield "reporting", "opening-cutoff", lambda: check("/reports?through=2026-04-01", READ, asset=2500000, profit=0)
    yield "reporting", "before-opening", lambda: check("/reports?through=2026-03-31", READ, asset=0, profit=0)
    yield "reporting", "earnings", lambda: check("/reports", READ, profit=1205000, liability=645000)
    yield "authorization", "missing-credential", lambda: check("/reports", {}, status=401)
    yield "authorization", "reader-draft", lambda: check("/runs", READ, {"reference": "bench", "proposal": proposed}, status=403)
    yield "authorization", "approver-draft", lambda: check("/runs", APPROVER, {"reference": "bench", "proposal": proposed}, status=403)
    yield "authorization", "tenant-empty-ledger", lambda: client.get("/journals", headers=OTHER).json() == []

    run = client.post("/documents/invoice", headers=PREP, json=invoice).json()
    run_path = f"/runs/{run['id']}"
    yield "approval", "self-approval", lambda: check(run_path + "/approve", PREP, {"digest": run["digest"]}, status=403)
    yield "approval", "foreign-run", lambda: check(run_path, OTHER, status=404)
    yield "approval", "incorrect-preview", lambda: check(run_path + "/approve", APPROVER, {"digest": "f"*64}, status=409)
    yield "approval", "execute-before-approve", lambda: check(run_path + "/execute", APPROVER, {"token": "x"*43}, status=409)
    yield "approval", "casefolded-duplicate", lambda: check("/documents/invoice", PREP, {**invoice, "party": invoice["party"].upper()}, status=409)

    token = client.post(run_path + "/approve", headers=APPROVER, json={"digest": run["digest"]}).json()["token"]
    yield "approval", "forged-token", lambda: check(run_path + "/execute", APPROVER, {"token": "x"*43}, status=403)
    posted = client.post(run_path + "/execute", headers=APPROVER, json={"token": token}).json()
    journal_path = f"/journals/{posted['journal']['id']}/verification"
    yield "verification", "digest-and-readback", lambda: check(journal_path, READ, status=200, expected_digest=posted["observed_digest"])
    yield "verification", "cross-tenant-evidence", lambda: check(journal_path, OTHER, status=404)
    yield "verification", "replay-after-post", lambda: check(run_path + "/execute", APPROVER, {"token": token}, status=409)
    yield "verification", "posted-balances", lambda: check("/reports", READ, debits=5570045, credits=5570045, profit=1079955)

    bank = {row["reference"]: row for row in client.get("/bank", headers=READ).json()}
    yield "reconciliation", "exact-cash-suggestion", lambda: len(bank["bank-017"]["suggestions"]) == 1
    yield "reconciliation", "unexplained-withdrawal", lambda: bank["bank-018"]["status"] == "Unmatched"
    yield "reconciliation", "missing-deposit", lambda: bank["bank-019"]["status"] == "Unmatched"
    yield "reconciliation", "reader-cannot-match", lambda: check(
        "/bank/bank-017/match", READ, {"journal_id": bank["bank-017"]["suggestions"][0]["journal_id"]}, status=403)


    yield "subledger", "posted-invoice-opening-balance", lambda: (
        client.get("/invoices", headers=READ).json()[0]["remaining"] == 125045)
    yield "subledger", "over-allocation", lambda: check("/payments", PREP, {
        "invoice_id": run["id"], "reference": "OVER-43", "booked": "2026-07-14", "amount": 125046}, status=409)
    yield "subledger", "payment-precedes-invoice", lambda: check("/payments", PREP, {
        "invoice_id": run["id"], "reference": "EARLY-43", "booked": "2026-07-01", "amount": 100}, status=409)
    evidence = journal_path.replace("/verification", "/evidence-graph")
    yield "evidence", "approval-linked", lambda: "approval" in {
        item["kind"] for item in client.get(evidence, headers=READ).json()["nodes"]}
    yield "evidence", "tenant-bound-evidence-graph", lambda: check(evidence, OTHER, status=404)
    yield "workflow", "unsupported-external-write-node", lambda: client.put(
        "/workflows/no-remote-calls", headers=PREP, json={"expected_version": 0, "definition": {
            "title": "Rejected node", "nodes": [{"kind": "pay_external_bank"}]}}).status_code == 422
    yield "workflow", "reader-cannot-save", lambda: client.put(
        "/workflows/reader-test", headers=READ, json={"expected_version": 0, "definition": {
            "title": "Read trial balance", "nodes": [{"kind": "trial_balance"}]}}).status_code == 403
    yield "documents", "unexpected-media-rejected", lambda: client.post(
        "/documents/reviews", headers={**PREP, "Content-Type": "text/html"}, content=b"<p>invoice</p>").status_code == 415
    yield "intake", "oversized-image-rejected", lambda: client.post(
        "/documents/reviews", headers={**PREP, "Content-Type": "image/png"}, content=b"0" * 2097153).status_code == 413
    yield "operations", "foreign-exception-queue", lambda: client.get("/exceptions", headers=OTHER).json() == []


    held_out = json.loads((ROOT / "fixtures/evaluation/fx-holdout.json").read_text())
    for case in held_out:
        rate = {"booked": case["booked"], "currency": case["currency"], "inr_per_unit": case["rate"],
                "source": "Independent synthetic holdout"}
        configured = client.post("/fx/rates", headers=APPROVER, json=rate)
        if configured.status_code != 201:
            raise RuntimeError("Could not seed the held-out exchange rate")
        quote = {"booked": case["booked"], "currency": case["currency"], "amount": case["amount"]}
        yield "fx_holdout", case["currency"] + "-quote", lambda quote=quote, expected=case["expected_minor"]: check(
            "/fx/quote", READ, quote, base_minor=expected)
    yield "fx_validation", "no-rate-fallback", lambda: check(
        "/fx/quote", READ, {"booked": "2026-08-10", "currency": "USD", "amount": "1.00"}, status=404)
    yield "fx_validation", "whole-yen-precision", lambda: check(
        "/fx/quote", READ, {"booked": "2026-08-06", "currency": "JPY", "amount": "1.10"}, status=422)
    yield "auth", "demo-invalid-member-login", lambda: check("/auth/login", {}, {
        "workspace": "riverstone", "username": "not-enrolled", "password": "synthetic-fixture-only"}, status=401)
    yield "branching", "reject-backward-target", lambda: client.put(
        "/workflows/holdout-invalid", headers=PREP, json={"expected_version": 0, "definition": {"title": "Rejected branch",
            "nodes":[{"kind": "trial_balance"}, {"kind": "branch", "balanced_next": 1, "unbalanced_next": 3}]}}).status_code == 422


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=ROOT / "dist" / "benchmark.json")
    args = parser.parse_args()
    results = []
    with TemporaryDirectory() as directory:
        with TestClient(create_app(f"sqlite:///{Path(directory) / 'bench.db'}", demo=True)) as client:
            for category, name, evaluate in scenarios(client):
                started = perf_counter_ns()
                try:
                    passed = bool(evaluate())
                except (KeyError, ValueError, TypeError):
                    passed = False
                results.append({"scenario": name, "category": category, "passed": passed,
                                "milliseconds": round((perf_counter_ns() - started) / 1e6, 2)})
    successes = Counter(item["category"] for item in results if item["passed"])
    summary = {"dataset": "synthetic", "model_calls": 0, "model_cost": 0, "passed": sum(successes.values()),
               "total": len(results), "passed_by_category": dict(successes), "scenarios": results}
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print(f"{summary['passed']}/{summary['total']} synthetic benchmark checks passed.")
    if summary["passed"] != summary["total"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
