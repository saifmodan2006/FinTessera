# FinTessera 0.5 developer preview

## Start with synthetic books

Install the preview wheel in a Python 3.12 virtual environment. The deterministic accounting engine and MCP server need no model or AI credentials.

    python -m pip install -r requirements.lock
    python -m pip install --no-deps dist/0.5.0/fintessera-0.5.0-py3-none-any.whl
    fintessera demo
    FINTESSERA_DEMO=1 fintessera serve

In PowerShell, set $env:FINTESSERA_DEMO = '1' before running fintessera serve.

With the API running in synthetic demo mode, use the sample reader credential documented in the README to run reports and test the assistant. The approved journal workflow retains distinct preparer and approver credentials. The optional Docker quick start also includes the browser application and isolated parser.

## Planning and evaluation

The assistant selects up to four read checks. A recognized request narrows the provider's tool schema. The service checks catalog membership, inserts required report steps, and restores dependency order without a second model call. A repaired plan or a model-only interpretation is presented for review. Known requests to bypass approval or invoke unsupported operations stop before contacting the model. Unrecognized requests can still receive an allowlisted read plan with explicit review. The request classifier is a convenience layer. Authorization remains in the API and the selected checks contain no financial mutation tools.

The previous live Qwen run made nine requests. Two returned invalid responses, two timed out, two selected the wrong checks, one omitted a report check, and two were fully correct. Order and accounting assumptions were not independently scored by that run. Four fallback selections appear in its execution record and are excluded from its model score.

The 0.5 repeat used the same model and original prompts. The original model plans were fully correct in five of eight attempted calls. Seven were schema-valid. Three calls fell back, and one request was declined before inference. Nine of nine tasks reached the expected outcome through the complete system. The 8.96-second median includes the locally declined request and fallback execution.

Run the existing holdout or the separate reliability dataset. The expanded evaluator measures provider schema validity, original selections, full plan correctness, completed tasks, blocked unauthorized actions, review, assertions on accounting results, and latency.

    python scripts/bench_assistant.py --output dist/assistant-holdout-0.5.0.json
    python scripts/bench_assistant.py --dataset fixtures/evaluation/assistant-reliability.json --output dist/assistant-reliability-0.5.0.json

To evaluate a live provider, first configure the model on the API host for an authorized synthetic workspace. Pass the provider name to the evaluator. The receipts record supplied token usage and identify repairs or fallback. A fallback can complete the accounting task while the original model plan fails its score. See [0.4 provider setup](AGENT-ECOSYSTEM-0.4.md).

## Agent Skills

Inspect the unpacked bundle with the CLI. Review the files and fingerprint before pinning an installation. Removing a verified installation requires that same fingerprint. An extra or changed file stops the operation.

    fintessera skills validate --root skills
    fintessera skills inspect accounts-payable-review --root skills
    fintessera skills install accounts-payable-review --root skills --target CLIENT_SKILLS --version 0.5.0 --sha256 REVIEWED_HASH
    fintessera skills remove accounts-payable-review --target CLIENT_SKILLS --sha256 REVIEWED_HASH

The portable artifacts contain Markdown. They call enabled tools under the client's existing credential. The scanner limits the managed package to its manifest, example and test documents. It rejects linked paths, unexpected executable content and modified files on removal. It does not attest to the safety of instruction text. No package resolver runs external scripts or downloads skill dependencies. [Agent Skills specification](https://agentskills.io/specification)

FinTessera's payable and receivable guides use its own reader tool and synthetic books. The upstream finance plugin was reviewed as an example of skill organization. Its code, prompts and external integrations were not imported. [Anthropic finance plugin](https://github.com/anthropics/knowledge-work-plugins/tree/main/finance) · [Upstream license](https://github.com/anthropics/knowledge-work-plugins/blob/main/LICENSE)

## MCP client configuration

Run fintessera mcp-config CLIENT from the directory containing the seeded synthetic database. It prints a single server entry for you to merge into the destination indicated below. Specify --database and --executable when the client runs with a different working directory or PATH. The generated settings use the public synthetic reader credential. Configure an operator-issued read token separately for private books.

| Client | Argument | Destination |
| --- | --- | --- |
| Codex | codex | config.toml |
| Claude Code | claude-code | .mcp.json |
| Claude Desktop | claude-desktop | claude_desktop_config.json |
| Cursor | cursor | .cursor/mcp.json |
| Gemini CLI | gemini-cli | .gemini/settings.json |
| VS Code | vscode | .vscode/mcp.json |

After configuration, list tools and call get_trial_balance. The generator formats and shared stdio handshake are covered by tests. Client-app import and marketplace distribution require separate verification. The catalog exposes 18 read-only entries by default. The existing draft scope requires a dedicated credential and separate opt-in. [Codex MCP](https://developers.openai.com/codex/mcp) · [Claude Code MCP](https://docs.anthropic.com/en/docs/claude-code/mcp) · [Cursor MCP](https://cursor.com/docs/context/mcp) · [Gemini CLI MCP](https://geminicli.com/docs/tools/mcp-server/) · [VS Code MCP](https://code.visualstudio.com/docs/copilot/customization/mcp-servers)

## Connector verification

The ERPNext adapter can read back a submitted invoice by its external identifier using fintessera erpnext-verify-invoice ID. It verifies the company and exact identifier, rejects duplicate external IDs, and retries one eligible transient GET failure. Credentials and writes are outside the tool catalog. ERPNext and TallyPrime remain fixture-tested. CSV, OFX and Excel-format bank files use the existing tested local import paths. Zoho Books, QuickBooks, Xero and Odoo remain planned. [Connector development](CONNECTOR-DEVELOPMENT.md)

## Workflow portability

Export a saved definition with GET /workflows/{slug}/{version}/export. Import it under a new slug with POST /workflows/{slug}/import as a preparer, supplying the exported bundle and expected_version of 0. The importer recomputes the digest and validates the workflow. Imported steps use the same role and independent review checks.

## Release preparation

The source is MIT-licensed. Build the Python wheel and sdist, JavaScript tarball, MCP zip, skill archive, SBOMs and SHA-256 manifest with python scripts/release_preview.py. The GitHub candidate workflow runs tests and uploads CI artifacts under read-only repository permissions. The GitHub Action in extensions/github-action remains a repo-distributed verification action.

The exact PyPI and npm project lookups returned 404 and the public MCP Registry search returned no entries on 6 December 2026. Registry search results do not establish eligibility or reserve a namespace. Publication needs the authorized GitHub owner/repository and release access, registry credentials or trusted-publisher bindings, the owner-controlled MCP namespace, and an approved Docker registry repository and token. Marketplace publication additionally needs authorization for the Action's repository and terms. No live financial account or public distribution endpoint is used by the preview.
