# FinTessera 0.3.0 developer preview

This release adds operator-managed workspace members, scoped session and API credentials, offline document parsing in a separate container, scheduled and conditional review workflows, XLSX bank statement intake, dated foreign invoice conversion, before-and-after FX review, and controlled MCP draft preparation.

## Build and verify

    docker compose up -d --build --wait
    python -m pytest
    python scripts/bench.py --output dist/benchmark-0.3.0.json
    python scripts/golden.py --expanded --preview --output dist/golden-0.3.0.json
    python scripts/release_preview.py

The release script produces the Python wheel and source archive, npm SDK tarball, MCP bundle, skill bundle, SHA-256 digests and CycloneDX inventories for Python and web dependencies. The GitHub workflow assembles a release candidate and exposes artifacts for review.

## Publication handoff

No destination is inferred from the local GitHub login. Choose the project owner and create a remote only after authorization and final data and license review. Verify ownership and package-name availability again before publishing. In the repository, create a draft prerelease with the versioned release notes and reviewed artifacts. Tag the reviewed commit. The build workflow does not publish.

- PyPI requires an authorized project and configured Trusted Publisher environment. [PyPI Trusted Publishing](https://docs.pypi.org/trusted-publishers/)
- npm requires ownership of the selected package name or organization scope and an approved publisher workflow.
- Container distribution requires an authorized registry namespace and an explicitly selected image set. The database base image remains a separate upstream image.
- Register the MCP bundle only after a supported package repository hosts the verified artifact and the MCP namespace proof is available.
- Publish the GitHub Action from the reviewed repository commit. Keep scoped reader credentials in the consumer's secret store.

The Git history secret scan covers reachable refs and checks for known secret patterns. A clean scan does not certify the absence of personal information or grant redistribution rights. Review tracked fixtures, screenshots, notices, and package inventories before publication.
## Authorized workspace quick start

In a separate local database, initialize a managed workspace and have the database operator enroll distinct users. The enrollment command takes the password interactively.

    fintessera init "My workspace" --start 2026-04-01 --end 2027-03-31 --managed
    fintessera member enroll WORKSPACE_ID accountant-user --role accountant
    fintessera member enroll WORKSPACE_ID approver-user --role approver
    fintessera member api WORKSPACE_ID accountant-user --days 30

The browser login accepts workspace ID, username and password. The service credential in the final command is read-only. Use member reset to set a replacement password and revoke the previous sessions. The separate member draft-api command is for controlled MCP journal drafting.

## Artifacts and tests

The npm and PyPI lookups for the exact name returned not found. GitHub search returned no repositories matching the exact project name query at check time. Availability can change, and it does not establish ownership. No remote was configured and no package or registry namespace was registered.

The benchmark includes a small held-out FX file with manually specified expected values. It measures deterministic synthetic API calls, not throughput under load or financial accuracy in production.
