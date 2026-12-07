# Reviewed external accounting reference

FinTessera can fetch and inspect Open Accountant's Invoice Aging skill from revision `f5abe381f24b5b7d59f1d0b4a825b14494ff2034`. The command verifies separate SHA-256 pins for the original `SKILL.md` and MIT license. It copies the original attribution and instructions byte for byte into a revision-specific review directory. [Pinned upstream source](https://github.com/openaccountant/skills/tree/f5abe381f24b5b7d59f1d0b4a825b14494ff2034/business/invoice-aging)

```sh
fintessera reviewed-skill
fintessera reviewed-skill --review-dir ./accounting-references
fintessera reviewed-skill --source ./reviewed-source
```

Use `--source` with a normal local directory containing exactly the two pinned files. Place `--review-dir` outside any automatically loaded agent skill directory. The reviewed content is a manual reference. The upstream's Wilson search tool is an unmet dependency. Its spreadsheet workflow uses different bucket definitions, so use FinTessera's native aging report for the posted ledger. The importer grants no permissions and starts no scripts.

The scan checks for instruction overrides, executable snippets, external references and declared tool permissions. File restrictions and the content pins also reject substituted instructions and extra files. General package dependency resolution and automated update and rollback remain open.

## Open Financial Technologies vendor statement reconciliation

`fintessera reviewed-skill --name vendor-statement-reconciliation --review-dir ./accounting-references` inspects and copies the MIT-licensed skill and license at revision `8cbec39ce6c121c8d91cd637e8e09f2ba812e5f4`. The pins cover each original file separately. The command copies only those two files and reports the mapped capability. [Pinned upstream skill](https://github.com/bankopen/finance-skills/tree/8cbec39ce6c121c8d91cd637e8e09f2ba812e5f4/vendor-statement-reconciliation)

The reviewed adapter accepts normalized INR supplier open items at a single cutoff and maps them to FinTessera's comparison engine. Call `POST /skills/external/vendor-statement-reconciliation/check` with the existing purchase-statement schema. The result identifies the pinned upstream revision and includes differences and posted journal references. MCP clients may call `reconcile_counterparty_statement` with the same inputs. The adapter runs FinTessera code and requires reader access. Upstream timing hypotheses, approximate matching and statutory interpretation remain subjects for an accountant.
