# Release preparation

FinTessera 0.1.0 is a local preview. No remote repository, packages, marketplace entries or image tags have been published.

## Build artifacts

```sh
python -m pip install -r requirements.lock -r requirements-test.in
python -m build
npm pack ./packages/sdk --pack-destination dist
docker compose build
```

The Python wheel and sdist contain the service, CLI, ledger, migration code and stdio MCP server. The npm tarball contains the client with TypeScript declarations. Docker Compose builds separate API and Next.js images with content-pinned Python, Node and PostgreSQL base images. Build outputs and SHA-256 hashes are in dist.

The npm registry, PyPI project endpoint and GitHub account endpoint returned HTTP 404 for the exact name fintessera during the local check. Those responses do not reserve a name or prove registration eligibility. Domain registration and namespace control were not confirmed.

Public release requires authorized GitHub and registry ownership, approved publishing credentials, a production threat-model review and accounting review appropriate to the stated scope.
