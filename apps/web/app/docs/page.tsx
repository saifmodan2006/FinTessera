import Link from "next/link";

export default function Documentation() {
  return <main className="public-docs">
    <nav aria-label="Product"><Link href="/">FinTessera home</Link> · <Link href="/workspace?demo=1">Open synthetic workspace</Link></nav>
    <h1>FinTessera developer preview</h1>
    <p>Run the accounting workspace locally with synthetic records and no model API key.</p>
    <h2>Five-minute setup</h2>
    <pre><code>docker compose up -d --build --wait</code></pre>
    <p>Open the synthetic workspace and upload a sample invoice. Check the extracted fields, create a draft,
      and sign in with the separate synthetic approver credential described in the checkout README.</p>
    <h2>Develop and verify</h2>
    <pre><code>python scripts/golden.py --expanded --preview</code></pre>
    <p>The acceptance run starts a disposable PostgreSQL environment, verifies posting, and checks the backup restore.</p>
    <h2>Member access and tooling</h2>
    <p>The CLI supports operator-enrolled workspace accounts, read-only API credentials, reversible accounting
      actions and the local MCP service. Use <code>fintessera --help</code> from your configured environment.</p>
    <h2>Release scope</h2>
    <p>The preview supports local accounting review. Connector availability varies by verification level.
      Review the documented security and financial limitations before using sensitive records.</p>
  </main>;
}
