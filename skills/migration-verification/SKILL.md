---
name: migration-verification
description: Verify two normalized accounting exports and trace differences to source records.
---

# Verify an accounting migration

Review account mappings and currency precision with the accountant. Run `fintessera verify-migration SOURCE TARGET --config REVIEWED-CONFIG.json` for local CSV exports. For a workspace reader and supplied normalized data, call the `verify_accounting_migration` MCP tool. Use its recorded fingerprints, counts and categorized findings to review discrepancies.

Review critical integrity findings even when the two exports contain the same amounts. Investigate missing external identifiers and invoice or payment links before considering the migration acceptable. Keep the full comparison output with the authorization for the source material.

See the [example](examples/example.md) and [checks](tests/cases.md).
