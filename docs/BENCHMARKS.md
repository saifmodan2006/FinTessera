# FinTessera Bench

Run from the repository root after installing the package.

```sh
python scripts/bench.py
```

Scenarios use a fresh synthetic SQLite workspace and send requests through the same API as the application. They compare exact integer outcomes, role rejection, tenant isolation, reconciliation status, approval controls and evidence. Each scenario records its observed duration and pass or fail. Model usage and cost are zero because these scenarios call deterministic code. The generated report is dist/benchmark.json.

These scenarios measure the implemented workflows under controlled inputs. They do not substantiate accuracy on real accounting records, tax compliance, extraction on arbitrary invoices, or real-world reconciliation precision and recall. The PostgreSQL acceptance script separately exercises restart recovery and simultaneous posting requests.

## Independent public preview holdout

The public preview dataset contains 44 independently specified synthetic requests. It was committed before measurement. Expected checks, approval outcomes and audited financial values stay fixed. The deterministic planner and the local Qwen3 run use the same dataset. A separate execution measure checks what happened after repair or fallback. The evaluator also compares reports before and after the run, distinguishes original model selection from fallback, and leaves costs unreported when billing data is unavailable.

    python scripts/bench_assistant.py --dataset fixtures/evaluation/public-preview-holdout.json --output dist/assistant-public-deterministic-0.5.0.json
