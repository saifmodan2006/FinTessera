# FinTessera Bench

Run from the repository root after installing the package.

```sh
python scripts/bench.py
```

Scenarios use a fresh synthetic SQLite workspace and send requests through the same API as the application. They compare exact integer outcomes, role rejection, tenant isolation, reconciliation status, approval controls and evidence. Each scenario records its observed duration and pass or fail. Model usage and cost are zero because these scenarios call deterministic code. The generated report is dist/benchmark.json.

These scenarios measure the implemented workflows under controlled inputs. They do not substantiate accuracy on real accounting records, tax compliance, extraction on arbitrary invoices, or real-world reconciliation precision and recall. The PostgreSQL acceptance script separately exercises restart recovery and simultaneous posting requests.
