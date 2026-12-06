import Image from "next/image";
import Link from "next/link";
import { ArrowRight, FileText, ListChecks, ShieldCheck } from "lucide-react";

export default function Home() {
  return <main className="landing">
    <header className="site-header">
      <Link className="brand" href="/"><Image src="/mark.svg" alt="" width={36} height={36} /> FinTessera</Link>
      <nav aria-label="Product"><Link href="#workflow">How it works</Link><Link href="/docs">Documentation</Link><Link href="/workspace">Workspace</Link></nav>
    </header>
    <section className="hero">
      <div>
        <p className="eyebrow">Open-source accounting automation</p>
        <h1>From source document<br />to verified ledger.</h1>
        <p className="hero-copy">Prepare an invoice, preview what it will change, and record the approved entry with evidence attached.</p>
        <Link className="button primary" href="/workspace?demo=1">Open demo workspace <ArrowRight size={17} aria-hidden /></Link>
        <p className="sample-note">Explore with synthetic books and no AI account.</p>
      </div>
      <div className="hero-flow" aria-label="Invoice processing stages">
        <div className="flow-header"><span>Invoice to ledger</span><span className="pill">Example</span></div>
        <ol>
          <li><span className="flow-icon"><FileText size={20} aria-hidden /></span><div><strong>Extract invoice fields</strong><small>Marigold Packaging · ₹1,250.45</small></div></li>
          <li><span className="flow-icon"><ListChecks size={20} aria-hidden /></span><div><strong>Review financial impact</strong><small>Debit expenses · Credit trade payables</small></div></li>
          <li><span className="flow-icon"><ShieldCheck size={20} aria-hidden /></span><div><strong>Approve and verify</strong><small>Read back journal lines and source evidence</small></div></li>
        </ol>
      </div>
    </section>
    <section id="workflow" className="how">
      <p className="eyebrow">How it works</p>
      <h2>Trace every figure to its source.</h2>
      <div className="features">
        <article><h3>Simulate</h3><p>Preview debits, credits and statement changes before posting.</p></article>
        <article><h3>Review</h3><p>A separate approver reviews the exact version of the proposed entry.</p></article>
        <article><h3>Verify</h3><p>Compare posted lines with the approved entry and download the result.</p></article>
      </div>
    </section>
    <footer>FinTessera · Intelligent Automation. Trusted Accounting.</footer>
  </main>;
}
