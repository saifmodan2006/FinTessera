# Verification

Run `python -m pytest tests/test_stripe_settlements.py tests/test_mcp.py tests/test_agents_skills.py`. Assert exact balance, source claims, readback digests, company-scoped payout lookup, and successful discovery of the read-only MCP tool with an authorized reader.
