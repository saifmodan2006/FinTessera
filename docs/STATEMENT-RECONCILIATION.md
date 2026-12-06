# Supplier and customer statement reconciliation

In **Invoices**, open **Reconcile a statement** and choose a JSON open-item export. The comparison uses the statement's party, invoice direction and explicit cutoff. It reports matching invoices, differing balances, statement-only items and books-only items. It includes the matched journal ID and a canonical input fingerprint. Use the journal ID to inspect posted evidence. The comparison makes no accounting changes.

```json
{
  "direction": "purchase",
  "party": "Marigold Packaging",
  "as_of": "2026-07-12",
  "currency": "INR",
  "lines": [{"invoice": "INV-2026-281", "outstanding_minor": 125045}]
}
```

Use `sale` for a customer statement. Amounts are integer paise and references must be unique, ignoring case. Up to 500 statement lines are supported. Include separate lines even if offsetting differences produce a zero total. Only posted invoice balances and their effective allocations and reversals are compared. For foreign invoices, use the posted INR carrying balance. The result identifies the original currency for review. Advance payments, credit notes and opening journal balances are outside this import format.

For automation, submit the same object to `POST /invoices/reconcile-statement` using a workspace reader credential, or provide it under the `statement` argument to the read-only stdio tool `reconcile_counterparty_statement`.
