# FinTessera roadmap

The 0.11.0 preview adds Stripe and Shopify review, authorized portfolio task summaries, portable firm and retail close workflows, selected-file Drive intake and dated statutory evidence checks. [Feature matrix](FEATURE-MATRIX.md) · [Implementation evidence](IMPLEMENTATION-STATUS.md)

The 0.7.0 developer preview adds approval-controlled INR credits, dated close preparation, grouped bank reconciliation, standalone workbook automation, and native self-hosted n8n integration. [Public downloads](https://github.com/saifmodan2006/FinTessera/releases) · [Implementation evidence](IMPLEMENTATION-STATUS.md)

The 0.8.0 developer preview runs statement and purchase checks inside dated close packets, supports approval-controlled adjustment drafts, and reconciles mixed-sign INR groups. The close package is readable through both supported MCP transports and the native n8n node. [0.8.0 release](https://github.com/saifmodan2006/FinTessera/releases/tag/v0.8.0)

The 0.9.0 developer preview adds managed organizations, optional OpenID Connect, an OAuth-protected MCP reader, dynamic close periods, direct cash flow, budgets and invoice-based forecasts. [0.9.0 release](https://github.com/saifmodan2006/FinTessera/releases/tag/v0.9.0)

## Next verification milestones

- Run the populated ERPNext verifier in an authorized disposable company and verify TallyPrime against reviewed exports from a licensed installation. [ERPNext issue](https://github.com/saifmodan2006/FinTessera/issues/11)
- Extend delegated onboarding, service identity lifecycle, deployment-specific identity testing, and configurable audit retention.
- Extend e-commerce to verified additional gateway and marketplace formats, order-to-payment links, inventory evidence and automatic exception routing.
- Verify Google Picker with an authorized synthetic account and add reviewed folder collection and client reminders.
- Extend the statutory registry with independently reviewed rules, current sources and eligible payroll preparation.
- Expand external bundle version management and verify supported client applications. Complete owner setup for additional package registries and the separate remote MCP authorization track. [Registry setup](REGISTRY-DISTRIBUTION.md) · [Remote MCP issue](https://github.com/saifmodan2006/FinTessera/issues/12)

See [the feature matrix](FEATURE-MATRIX.md) for the current scope. No milestone date is implied.
