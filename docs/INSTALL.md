# Installation profiles

Use Python 3.12 for the local accounting service and Node.js 24 for the browser development tools and SDK. Verify every downloaded asset against `SHA256SUMS`. Synthetic books need no AI provider account. [GitHub release](https://github.com/saifmodan2006/FinTessera/releases/tag/v0.5.0)

| Profile | Install | Run |
| --- | --- | --- |
| Workspace | Clone the repository and install Docker with Compose | docker compose up -d --build --wait |
| Python CLI and API | Install pinned dependencies and the wheel | fintessera --help |
| Stdio MCP | Install the wheel, seed a demo database and supply a reader credential | fintessera mcp |
| Agent Skills | Unpack the skills archive and inspect the selected skill | fintessera skills install |
| JavaScript SDK | Install the SDK tarball in a Node project | Import FinTessera from fintessera |

## Workspace quick start

    git clone --branch v0.5.0 --depth 1 https://github.com/saifmodan2006/FinTessera.git
    cd FinTessera
    docker compose up -d --build --wait

Open [the synthetic workspace](http://127.0.0.1:3017/workspace?demo=1). Simulate a sample invoice draft. Sign in with the separate demo approver, review the digest, and post. Download verification from the general ledger. Docker binds the demo ports to loopback.

## Python CLI and API

In an activated Python 3.12 virtual environment, run these commands against the extracted release source and wheel.

    python -m pip install -r requirements.lock
    python -m pip install --no-deps ./fintessera-0.5.0-py3-none-any.whl
    fintessera demo

For a local API session, set FINTESSERA_DEMO to 1 and run fintessera serve. In a second terminal set FINTESSERA_TOKEN to the documented synthetic reader credential before running fintessera reports. The FastAPI reference is available at [local OpenAPI docs](http://127.0.0.1:8088/docs).

## MCP server and Agent Skills

Use a seeded database on the host where the stdio client runs. Generate settings with `fintessera mcp-config codex --database /absolute/path/to/fintessera.db`. Merge the generated block into the client's config. If it cannot find the executable, supply its absolute path with `--executable`. Run `get_trial_balance` from the MCP client with the synthetic reader.

Unpack the skills tarball and inspect a skill with `fintessera skills inspect trial-balance --root skills`. Supply that package's reviewed fingerprint and bundle version at installation. [MCP setup](MCP-PREVIEW.md) · [Agent and client compatibility](RELIABILITY-0.5.md)

## JavaScript and TypeScript SDK

    npm install ./fintessera-0.5.0.tgz

Use [the SDK example](https://github.com/saifmodan2006/FinTessera/tree/main/packages/sdk) to connect to the loopback API. Local tarball installation is the supported preview path while npm registry publication is pending.
