# Verification

Run `python -m pytest tests/test_organizations.py`. Confirm only granted companies appear, concurrent reports keep their own company totals, exports preserve scope and revoking the grant removes subsequent access.
