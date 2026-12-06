# Connector development

Use connectors.py as the entry point for connector capability metadata. External connectors receive operator configuration and should validate the endpoint and configured company before returning rows. Keep credentials out of reports, source fixtures and logs.

Normalize currency and represent monetary values with minor units or exact decimal input. Preserve the external ID, company and source provenance. Require documented linkages between readback evidence and any future write. A timeout after a write is not authorization to repeat it.

Develop against synthetic or officially supplied fixtures with documented redistribution terms. Verify invalid currency, duplicate IDs, permission denial, redirects, malformed responses and rate limits. Label fixture-only verification separately from results in an authorized sandbox or production instance.

The existing ERPNext and TallyPrime adapters, their contract tests, and the SDK source are starting points. See [Integrations](INTEGRATIONS.md) and [Security](SECURITY-MODEL.md).
