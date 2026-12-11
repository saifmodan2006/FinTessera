# Accounting firm portfolio tasks

Sign in to the practice's home company. The Overview shows current accounting tasks for the home company and clients with explicit read grants. The table counts high-priority cases, overdue assignments, missing-document cases, cases awaiting review, close packets awaiting review and failures on enabled schedules. The cutoff applies to deadline and close-period counts. The remaining columns show current open work.

Switch to an authorized company to inspect its financial reports or evidence. Accounting assignments and independent approval still use member credentials from the company that owns the case. Delegated organization administrators manage read grants through the existing controls.

The synthetic three-company scenario includes a practice, a retail client with a missing-document case, and a services client with a close packet waiting for review. A fourth company remains outside the accountant's grants. The test verifies that a revoked client disappears from the table on the next request.

Run `python -m pytest tests/test_firm_tasks.py tests/test_organizations.py`. Dedicated client-facing request submission and reminder delivery remain open.

