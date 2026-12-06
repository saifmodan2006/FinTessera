# Reviewed external accounting reference

FinTessera can fetch and inspect Open Accountant's Invoice Aging skill from revision `f5abe381f24b5b7d59f1d0b4a825b14494ff2034`. The command verifies separate SHA-256 pins for the original `SKILL.md` and MIT license. It copies the original attribution and instructions byte for byte into a revision-specific review directory. [Pinned upstream source](https://github.com/openaccountant/skills/tree/f5abe381f24b5b7d59f1d0b4a825b14494ff2034/business/invoice-aging)

```sh
fintessera reviewed-skill
fintessera reviewed-skill --review-dir ./accounting-references
fintessera reviewed-skill --source ./reviewed-source
```

Use `--source` with a normal local directory containing exactly the two pinned files. Place `--review-dir` outside any automatically loaded agent skill directory. The reviewed content is a manual reference. The upstream's Wilson search tool is an unmet dependency. Its spreadsheet workflow uses different bucket definitions, so use FinTessera's native aging report for the posted ledger. The importer grants no permissions and starts no scripts.

The scan checks for instruction overrides, executable snippets, external references and declared tool permissions. File restrictions and the content pins also reject substituted instructions and extra files. General package dependency resolution and automated update and rollback remain open.
