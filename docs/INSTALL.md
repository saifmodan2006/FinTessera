# Installation profiles

Use Python 3.12 for the local accounting service and Node.js 24 for the browser development tools and SDK. Verify every downloaded asset against `SHA256SUMS`. Synthetic books need no AI provider account. [GitHub releases](https://github.com/saifmodan2006/FinTessera/releases)

| Profile | Install | Run |
| --- | --- | --- |
| Workspace | Clone the repository and install Docker with Compose | docker compose up -d --build --wait |
| Python CLI and API | Install pinned dependencies and the wheel | fintessera --help |
| Stdio MCP | Install the wheel, seed a demo database and supply a reader credential | fintessera mcp |
| Agent Skills | Unpack the skills archive and inspect the selected skill | fintessera skills install |
| JavaScript SDK | Install the SDK tarball in a Node project | Import FinTessera from fintessera |
| Native n8n community node | Install the verified n8n tarball on a self-hosted instance | Import a workflow and assign a workspace reader credential |

## Workspace quick start

    git clone --branch v0.10.0 --depth 1 https://github.com/saifmodan2006/FinTessera.git
    cd FinTessera
    docker compose up -d --build --wait

Open [the synthetic workspace](http://127.0.0.1:3017/workspace?demo=1). Simulate a sample invoice draft. Sign in with the separate demo approver, review the digest, and post. Download verification from the general ledger. Docker binds the demo ports to loopback.

## Installation diagnostics

The setup diagnostics in the development source extend `fintessera doctor` with `--setup cli`, `demo`, `mcp`, `skills`, `sdk`, and `workspace`. For example, run `fintessera doctor --setup mcp` with the database and reader credential set to verify an actual stdio handshake. Use `--skills-root` for an unpacked skills bundle. Add `--check-erpnext` to verify that the configured credential can read its company and chart of accounts. An available connector read does not establish that administrative write permissions are disabled.

The diagnostics leave the database unchanged, redact credentials, and return exit status 1 when a check fails. The optional provider list reflects configuration detected by the application. The setup command sends no AI prompts. With no setup option, `fintessera doctor` retains its API health check.

## Python CLI and API

In an activated Python 3.12 virtual environment, run these commands against the extracted release source and wheel.

    python -m pip install -r requirements.lock
    python -m pip install --no-deps ./fintessera-0.10.0-py3-none-any.whl
    fintessera demo

For a local API session, set FINTESSERA_DEMO to 1 and run fintessera serve. In a second terminal set FINTESSERA_TOKEN to the documented synthetic reader credential before running fintessera reports. The FastAPI reference is available at [local OpenAPI docs](http://127.0.0.1:8088/docs).

## MCP server and Agent Skills

Use a seeded database on the host where the stdio client runs. Generate settings with `fintessera mcp-config codex --database /absolute/path/to/fintessera.db`. Merge the generated block into the client's config. If it cannot find the executable, supply its absolute path with `--executable`. Run `get_trial_balance` from the MCP client with the synthetic reader.

Unpack the skills tarball and inspect a skill with `fintessera skills inspect trial-balance --root skills`. Supply that package's reviewed fingerprint and bundle version at installation. [MCP setup](MCP-PREVIEW.md) · [Agent and client compatibility](RELIABILITY-0.5.md)

Use `fintessera mcp-http` for the optional loopback transport with a managed reader credential. The separately imported Open Accountant reference includes its original attribution and is for manual review. [Streamable HTTP](MCP-HTTP.md) · [External reference](EXTERNAL-SKILLS.md)

## JavaScript and TypeScript SDK

    npm install ./fintessera-0.10.0.tgz

Use [the SDK example](https://github.com/saifmodan2006/FinTessera/tree/main/packages/sdk) to connect to the loopback API. Local tarball installation is the supported preview path while npm registry publication is pending.
