import Link from "next/link";

const sections = [
  ["install", "Installation"],
  ["workflow", "Accounting workflow"],
  ["agent-tools", "Agent Skills and MCP"],
  ["providers", "AI providers"],
  ["connectors", "Connector compatibility"],
  ["reference", "API, CLI and SDK"],
  ["verify", "Benchmarks and contributing"],
  ["trust", "Security and limits"],
];

const repo = "https://github.com/saifmodan2006/FinTessera/blob/main";

export default function Documentation() {
  return <main className="public-docs" id="documentation">
    <nav className="docs-product-nav" aria-label="Product">
      <Link href="/">FinTessera</Link>
      <Link className="button" href="/workspace?demo=1">Open synthetic workspace</Link>
    </nav>
    <header className="docs-intro">
      <h1>Developer guide</h1>
      <p>Install the tools you need, try a synthetic accounting workflow, or connect an MCP client. Deterministic checks run without a model or paid API account.</p>
    </header>
    <div className="docs-layout">
      <nav aria-label="On this page" className="docs-sections">
        {sections.map(([id, label]) => <a key={id} href={"#" + id}>{label}</a>)}
      </nav>
      <article>
        <section id="install" aria-labelledby="install-heading">
          <h2 id="install-heading">Installation</h2>
          <p>For the full workspace, start the five local services with Docker Compose.</p>
          <pre><code>docker compose up -d --build --wait</code></pre>
          <p>Use the Python wheel for CLI and MCP-only installations. The JavaScript SDK is available as an npm tarball.</p>
          <p><a href={repo + "/docs/INSTALL.md"}>Installation profiles and package commands</a></p>
        </section>
        <section id="workflow" aria-labelledby="workflow-heading">
          <h2 id="workflow-heading">Accounting workflow</h2>
          <ol>
            <li>In Documents, use the synthetic invoice and simulate the draft.</li>
            <li>Sign in as the separate synthetic approver to review the digest and post.</li>
            <li>Open General ledger to download verification from the persisted journal.</li>
          </ol>
          <p>Workflows can bundle accounting checks, save checkpoints, and pause for independent review. Export a definition and verify its digest when importing it.</p>
        </section>
        <section id="agent-tools" aria-labelledby="agent-tools-heading">
          <h2 id="agent-tools-heading">Agent Skills and MCP</h2>
          <p>Validate a portable skill bundle and inspect its required tools before installation. Generate a stdio configuration for a seeded demo database.</p>
          <pre><code>{"fintessera skills validate --root skills\nfintessera mcp-config codex --database fintessera.db"}</code></pre>
          <p>The default gateway has 18 read tools. A separate scope and explicit server opt-in allow draft preparation. Approval and posting remain in the accounting workflow.</p>
          <p><a href={repo + "/docs/MCP-PREVIEW.md"}>MCP setup</a> · <a href={repo + "/docs/RELIABILITY-0.5.md"}>Skills and client settings</a></p>
        </section>
        <section id="providers" aria-labelledby="providers-heading">
          <h2 id="providers-heading">AI providers</h2>
          <p>The default planner is deterministic. Operator-configured OpenAI, Anthropic, Gemini, Ollama and compatible adapters can select supported checks for explicitly consented synthetic prompts. Review the plan before execution.</p>
          <p><a href={repo + "/docs/AGENT-ECOSYSTEM-0.4.md#providers"}>Provider setup and what leaves the workspace</a></p>
        </section>
        <section id="connectors" aria-labelledby="connectors-heading">
          <h2 id="connectors-heading">Connector compatibility</h2>
          <p>Import local CSV, OFX and supported Excel bank files. ERPNext has scoped read adapters. TallyPrime uses an authorized local XML export. Confirm verification scope before connecting an instance.</p>
          <p><a href={repo + "/docs/FEATURE-MATRIX.md"}>Feature and connector matrix</a></p>
        </section>
        <section id="reference" aria-labelledby="reference-heading">
          <h2 id="reference-heading">API, CLI and SDK</h2>
          <p>The local API serves OpenAPI at <code>/docs</code> on port 8088. Use the CLI help to locate commands for reports, workflow checks, connectors and evidence.</p>
          <pre><code>{"fintessera --help\nfintessera assistant plan \"Review the trial balance.\""}</code></pre>
          <p><a href={repo + "/packages/sdk/README.md"}>JavaScript SDK reference</a></p>
        </section>
        <section id="verify" aria-labelledby="verify-heading">
          <h2 id="verify-heading">Benchmarks and contributing</h2>
          <p>The isolated verification run checks posting, migrations, backup restore, and the Chromium workflows. The independent assistant benchmark reports model selections and fallback separately.</p>
          <pre><code>python scripts/golden.py --expanded --preview --browser</code></pre>
          <p><a href={repo + "/docs/BENCHMARKS.md"}>Benchmark method</a> · <a href={repo + "/CONTRIBUTING.md"}>Contribution guide</a></p>
        </section>
        <section id="trust" aria-labelledby="trust-heading">
          <h2 id="trust-heading">Security and limits</h2>
          <p>Use synthetic data in the developer preview. The ledger preserves posted entries, separates preparation and approval, and links a verified journal back to its source. GST comparison is limited to normalized input. Statutory filing and production readiness are outside the preview scope.</p>
          <p><a href={repo + "/docs/SECURITY-MODEL.md"}>Security and privacy</a> · <a href={repo + "/docs/ROADMAP.md"}>Roadmap and limitations</a></p>
        </section>
      </article>
    </div>
  </main>;
}
