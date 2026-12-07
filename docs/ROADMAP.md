# FinTessera roadmap

FinTessera v0.6.0 is the public developer preview. Current development adds approval-controlled INR credits, dated close preparation, grouped bank reconciliation, standalone workbook automation, and native self-hosted n8n integration. [Public downloads](https://github.com/saifmodan2006/FinTessera/releases/tag/v0.6.0) · [Implementation evidence](IMPLEMENTATION-STATUS.md)

## Next verification milestones

- Run the populated ERPNext verifier in an authorized disposable company and verify TallyPrime against reviewed exports from a licensed installation. [ERPNext issue](https://github.com/saifmodan2006/FinTessera/issues/11)
- Introduce a signed identity provider, organization administration, audit retention, and managed secrets before sensitive production use.
- Extend reconciliation to mixed-sign bank fees and foreign bank amounts, with accountant-reviewed examples of credits and period reversals.
- Extend close automation to source completeness, supplier and customer statements, purchase matching and adjustment preparation.
- Add independently reviewed India statutory rules with effective dates, original sources and review status.
- Expand external bundle version management and verify supported client applications. Complete owner setup for additional package registries and the separate remote MCP authorization track. [Registry setup](REGISTRY-DISTRIBUTION.md) · [Remote MCP issue](https://github.com/saifmodan2006/FinTessera/issues/12)

See [the feature matrix](FEATURE-MATRIX.md) for the current scope. No milestone date is implied.
