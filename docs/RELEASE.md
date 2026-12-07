# Release preparation

## 0.7.0 developer preview

The hosted candidate workflow verifies the Python wheel, SDK, portable skills, MCP startup, and native n8n tarball. It packages the exact source commit with checksums and synthetic financial, restart, security and browser evidence. FinTessera’s accounting controls and connector results are described in the implementation tracker. [Installation profiles](INSTALL.md) · [Scope and evidence](IMPLEMENTATION-STATUS.md)

Before using real books, have a qualified accountant review the chart of accounts, accounting treatment for credits and recovery decisions, and any statutory requirements. The preview documents separate sandbox, fixture, and published-artifact evidence.

## 0.5.0 developer preview

See [installation, test scope and publication requirements](RELIABILITY-0.5.md). The candidate workflow builds and uploads local-style artifacts for review.

## 0.4.0 local developer preview

Build the wheel, sdist, npm SDK tarball, MCP archive, skills bundle and inventories with `python scripts/release_preview.py`. Review the published scope in the [agent ecosystem guide](AGENT-ECOSYSTEM-0.4.md) and the latest outcomes in the [implementation status](IMPLEMENTATION-STATUS.md).

## 0.2.0 local preview

The expansion builds a Python wheel and source archive, npm SDK tarball, Docker images and an eight-playbook skill bundle. The verification script for the GitHub composite action is included in source. See [the expansion guide](EXPANSION-0.2.md) for supported inputs and shareable test scope.

    python -m build --outdir dist/0.2.0
    npm pack ./packages/sdk --pack-destination dist/0.2.0
    python -m tarfile -c dist/0.2.0/fintessera-skills-0.2.0.tar.gz skills
    docker compose up -d --build --wait
    python scripts/golden.py --expanded --output dist/golden-0.2.0.json

The default Compose setup remains on loopback and uses a synthetic workspace. Public namespaces and publishing credentials still need separate authorization.

## 0.1.0 baseline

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
