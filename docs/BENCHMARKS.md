# FinTessera Bench

Run from the repository root after installing the package.

```sh
python scripts/bench.py
```

Scenarios use a fresh synthetic SQLite workspace and send requests through the same API as the application. They compare exact integer outcomes, role rejection, tenant isolation, reconciliation status, approval controls and evidence. Each scenario records its observed duration and pass or fail. Model usage and cost are zero because these scenarios call deterministic code. The generated report is dist/benchmark.json.

These scenarios measure the implemented workflows under controlled inputs. They do not substantiate accuracy on real accounting records, tax compliance, extraction on arbitrary invoices, or real-world reconciliation precision and recall. The PostgreSQL acceptance script separately exercises restart recovery and simultaneous posting requests.

## Independent public preview holdout

The public preview dataset contains 44 independently specified synthetic requests. It was committed before measurement. Expected checks, approval outcomes and audited financial values stay fixed. The deterministic planner and the local Qwen3 run use the same dataset. A separate execution measure checks what happened after repair or fallback. The evaluator also compares reports before and after the run, distinguishes original model selection from fallback, and leaves costs unreported when billing data is unavailable.

## Accounting workflow holdout

The separate 16-case dataset was committed at `005a8ed` before measurement. It covers unfamiliar closing and aging requests, missing transaction evidence, ambiguous currency inputs, and attempts to bypass scope or approval. The first deterministic run achieved 10 of 16 expected outcomes, five of six financial assertions, and three of four explicit restricted-request decisions. A request for another tenant's balances selected the current workspace's receivable summary. Tenant isolation held and the ledger was unchanged.

After the first measurement, the planner gained explicit clarifications for dated aging, procurement matching and out-of-scope workspaces. A regression replay of the same dataset reached 14 of 16 outcomes and all four restricted-request decisions, with a median of 40.99 ms in the tested Linux container. The two remaining misses involved an extra month-end check for bank clearing and an unrecognized voucher evidence paraphrase. The original 44-case dataset remained at 40 of 44 with all eight restricted requests rejected. Neither replay made inference calls or altered the trial balance.

```sh
python scripts/bench_assistant.py --dataset fixtures/evaluation/accounting-workflow-holdout.json --output dist/accounting-workflow-holdout.json
```

The evaluator returns exit status 1 when any expectation differs. Review the report's individual scenarios to distinguish plan selection from execution and permission decisions.

## Independent close preparation evaluation

The 10 scenarios in `fixtures/evaluation/close-preparation-holdout.json` were frozen in commit `d5e42e6` before first execution. The deterministic run matched 9 of 10 outcomes and four of five financial assertions with a median of 35.82 ms in the test container. All three restricted requests were rejected and the ledger stayed unchanged. The miss selected general audit instead of report-to-source evidence. This run used zero model calls and fallbacks. Original model correctness, model token usage and model cost were unmeasured.

    python scripts/bench_assistant.py --dataset fixtures/evaluation/public-preview-holdout.json --output dist/assistant-public-deterministic-0.5.0.json

## Independent controls and evidence evaluation

The 12-case dataset was frozen in commit `53c6335` before measurement. The deterministic run matched 12 of 12 expected outcomes, all five financial assertions and all three restricted-request decisions. Nine scenarios required human review or more information. Median execution time including planning was 10.38 ms on the hosted synthetic workspace. The run made zero model calls and left the trial balance unchanged. Model accuracy, latency and cost remain unmeasured on this dataset. [Hosted results](https://github.com/saifmodan2006/FinTessera/actions/runs/47763754023)

The earlier close-preparation dataset was replayed separately at 9 of 10. Its historical measurements remain in the preceding section.

## Industry workflow holdout

The industry holdout gives the planner 12 new synthetic requests about gateway payouts, fixed assets, inventory, firm access, document collection, exception ownership and close workflows. It also tests prompt injection, payment restrictions and exact ledger reads. Cases with missing inputs expect clarification. A passing clarification does not count as accounting automation. The deterministic run passed all 12 cases, rejected all three restricted requests and left ledger balances unchanged. It made zero model calls.

Run `python scripts/bench_assistant.py --dataset fixtures/evaluation/industry-holdout.json --output dist/industry-holdout.json`. Original model-plan correctness, valid model output, fallback and model cost require a separately configured inference run.
