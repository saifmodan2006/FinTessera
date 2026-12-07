"use client";

import { useState } from "react";
import type { FormEvent } from "react";
import { ArrowLeft, CheckCircle2, FileText, ShieldCheck, Upload } from "lucide-react";
import { JournalLines, Resource, RunTable, Table } from "./workspace";
import type { Api, Bank, Preview, Run, WorkspaceIdentity } from "./types";
import { json, money } from "./types";
import { DocumentQueue, ReviewExtract, type IntakeReview } from "./document-review";
import { BankBatchReview } from "./bank-batch-review";

const SAMPLE = {
  direction: "purchase", number: "INV-2026-281", party: "Marigold Packaging",
  booked: "2026-07-08", currency: "INR", total: "1250.45"
};

type Inputs = { api: Api; identity: WorkspaceIdentity; version: number; refresh: () => void };

export function Documents({ api, identity, version, refresh, review }: Inputs & { review: (run: Run) => void }) {
  const [file, setFile] = useState<File>();
  const [extract, setExtract] = useState<IntakeReview>();
  const [error, setError] = useState("");
  const [feedback, setFeedback] = useState("");
  const [busy, setBusy] = useState(false);

  async function upload(sample: boolean) {
    setError("");
    setFeedback("");
    setBusy(true);
    try {
      if (!sample && !file) throw new Error("Choose an invoice file.");
      const extension = file?.name.toLowerCase().split(".").pop();
      if (!sample && extension === "xlsx") {
        const runs = await api<Run[]>("/documents/invoice-workbook", {
          method: "POST", headers: { "Content-Type": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet" }, body: file,
        });
        refresh();
        setFeedback(`${runs.length} invoice drafts are available for review.`);
        return;
      }
      const media = extension === "pdf" ? "application/pdf" : extension === "png" ? "image/png"
        : extension === "jpg" || extension === "jpeg" ? "image/jpeg" : undefined;
      if (!sample && media) {
        const uploaded = await api<IntakeReview>("/documents/reviews", {
          method: "POST", headers: { "Content-Type": media }, body: file,
        });
        refresh();
        setExtract(uploaded);
        return;
      }
      const options = sample ? json(SAMPLE) : { method: "POST", body: file,
        headers: { "Content-Type": file?.name.toLowerCase().endsWith(".pdf") ? "application/pdf" : "application/json" } };
      const draft = await api<Run>("/documents/invoice", options);
      refresh();
      review(draft);
    } catch (err) { setError((err as Error).message); }
    finally { setBusy(false); }
  }

  return <>
    {identity.role === "preparer" && <section className="panel upload-panel">
      <span className="flow-icon"><FileText size={22} aria-hidden /></span>
      <div><h2>Prepare an invoice</h2><p>Use structured JSON or an XLSX invoice workbook for drafts. Upload a PDF, PNG, or JPEG for field review.</p>
        <form onSubmit={event => { event.preventDefault(); void upload(false); }}>
          <label htmlFor="invoice-file">Invoice file</label>
          <input id="invoice-file" type="file" accept=".json,.xlsx,.pdf,.png,.jpg,.jpeg,application/pdf,application/json,image/png,image/jpeg"
            onChange={event => setFile(event.target.files?.[0])} />
          <div className="actions"><button className="button primary" disabled={!file || busy}><Upload size={16} aria-hidden />
            {file?.name.toLowerCase().endsWith(".xlsx") ? "Prepare workbook drafts" :
              file && !file.name.toLowerCase().endsWith(".json") ? "Extract invoice" : "Prepare draft"}</button>
            {identity.synthetic && <button className="button" type="button" disabled={busy} onClick={() => upload(true)}>Use sample invoice</button>}</div>
        </form>
      </div></section>}
    {error && <p className="notice error" role="alert">{error}</p>}
    {feedback && <p className="notice" role="status">{feedback}</p>}
    {extract ? <ReviewExtract key={extract.id} data={extract} api={api} canPrepare={identity.role === "preparer"}
      close={() => setExtract(undefined)} done={run => { refresh(); review(run); }} /> :
      <DocumentQueue api={api} version={version} open={setExtract} />}
    <section className="panel"><div className="panel-heading"><h2>Invoice drafts and postings</h2></div>
      <Resource<Run[]> api={api} path="/runs" version={version}>{items =>
        <RunTable items={items.filter(item => item.evidence.kind === "invoice")} review={review} />}</Resource>
    </section>
  </>;
}

export function RunReview({ run, api, identity, close, refresh }: {
  run: Run; api: Api; identity: WorkspaceIdentity; close: () => void; refresh: () => void;
}) {
  const [item, setItem] = useState(run);
  const [preview, setPreview] = useState<Preview>();
  const [approvedToken, setApprovedToken] = useState("");
  const [error, setError] = useState("");
  const [feedback, setFeedback] = useState("");
  const [busy, setBusy] = useState(false);
  const [showRecovery, setShowRecovery] = useState(false);
  const retired = item.status === "verified" || item.status === "cancelled";

  async function perform(action: () => Promise<void>) {
    setError("");
    setBusy(true);
    try { await action(); }
    catch (err) { setError((err as Error).message); }
    finally { setBusy(false); }
  }

  return <div>
    <button className="text-button back" onClick={close}><ArrowLeft size={16} aria-hidden /> Back to list</button>
    <div className="page-heading"><div><h1>{item.proposal.memo}</h1>
      <p>Posting date {item.proposal.booked} · Prepared by {item.prepared_by}</p></div><span className="pill">{item.status}</span></div>
    <section className="panel review-panel"><div className="panel-heading"><h2>Proposed journal</h2><span>{item.proposal.currency}</span></div>
      <JournalLines lines={item.proposal.lines} />
      {item.evidence.kind === "invoice" && <details><summary>Extracted invoice fields</summary><pre>{JSON.stringify(item.evidence.fields, null, 2)}</pre></details>}
      {item.evidence.fx && typeof item.evidence.fx === "object" ? <details open>
        <summary>Foreign currency and booked INR evidence</summary>
        <pre>{JSON.stringify(item.evidence.fx, null, 2)}</pre>
      </details> : null}
      <p className="digest">Preview fingerprint <code>{item.digest}</code></p>
      <div className="actions">
        <button type="button" className="button" aria-expanded={showRecovery}
          onClick={() => setShowRecovery(current => !current)}>Check posting recovery</button>
        {!retired && <button className="button" disabled={busy}
          onClick={() => perform(async () => setPreview(await api<Preview>("/simulate", json(item.proposal))))}>Simulate posting</button>}
        {identity.role === "approver" && preview && !approvedToken &&
          (item.status === "pending" || (item.status === "approved" && (item.expires ?? Infinity) <= Date.now() / 1000)) &&
          <button className="button primary" disabled={busy} onClick={() => perform(async () => {
            const approval = await api<{token: string; expires: number}>(`/runs/${item.id}/approve`, json({ digest: item.digest }));
            setApprovedToken(approval.token);
            setItem({ ...item, status: "approved", expires: approval.expires });
            setFeedback("Approved. Post this entry within 10 minutes.");
          })}><ShieldCheck size={16} aria-hidden /> Approve reviewed entry</button>}
        {identity.role === "approver" && approvedToken && <button className="button primary" disabled={busy} onClick={() => perform(async () => {
          const result = await api<{status: string}>(`/runs/${item.id}/execute`, json({ token: approvedToken }));
          setApprovedToken("");
          setItem({ ...item, status: result.status });
          refresh();
          setFeedback("Posted and verified against the approved entry.");
        })}>Post approved journal</button>}
        {identity.role === "preparer" && item.status === "pending" &&
          <button className="button" disabled={busy} onClick={() => perform(async () => {
            const result = await api<Run>(`/runs/${item.id}/cancel`, { method: "POST" });
            setItem(result);
            refresh();
          })}>Cancel draft</button>}
      </div>
    </section>
    {error && <p className="notice error" role="alert">{error}</p>}
    {feedback && <p className="notice" role="status"><CheckCircle2 size={18} aria-hidden /> {feedback}</p>}
    {showRecovery && <section className="panel" aria-label="Posting recovery">
      <h2>Posting recovery</h2>
      <Resource<{ status: string; reason: string; journal_id: string | null }> api={api}
        path={`/runs/${item.id}/recovery`} version={item.status === "verified" ? 2 : item.status === "approved" ? 1 : 0}>
        {result => <><p>{result.reason}</p>{result.journal_id && <p>Saved journal <code>{result.journal_id}</code></p>}</>}
      </Resource>
    </section>}
    {preview && <section className="panel"><div className="panel-heading"><h2>Simulation</h2>
      <span className="pill">Debits and credits balance</span></div>
      <Table headings={["Account", "Before", "Change", "After"]} rows={preview.accounts.map(
        row => [row.code, money(row.before), money(row.change), money(row.after)])} empty="No affected accounts." />
      <Table headings={["Financial impact", "Change"]} rows={[
        ...Object.entries(preview.changes).map(([name, change]) => [name, money(change)]),
        ["Profit", money(preview.profit_change)]
      ]} empty="No changes." /></section>}
  </div>;
}

export function Reconciliation({ api, identity, version, refresh }: Inputs) {
  const [rowId, setRowId] = useState("");
  const [status, setStatus] = useState("All");
  const [filter, setFilter] = useState("");
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");
  async function action(work: () => Promise<string>) {
    setBusy(true);
    setError("");
    setMessage("");
    try { setMessage(await work()); refresh(); }
    catch (err) { setError((err as Error).message); }
    finally { setBusy(false); }
  }

  function upload(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = event.currentTarget;
    const file = new FormData(form).get("statement");
    if (!(file instanceof File) || !file.size) return;
    void action(async () => {
      const result = await api<{inserted: number; duplicates: number}>("/bank/import", {
        method: "POST", headers: { "Content-Type": file.name.toLowerCase().endsWith(".xlsx") ? "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
        : file.name.toLowerCase().endsWith(".ofx") ? "application/x-ofx" : "text/csv" }, body: file
      });
      form.reset();
      return `${result.inserted} imported · ${result.duplicates} duplicates`;
    });
  }

  return <>
    {identity.role === "preparer" && <form className="toolstrip" onSubmit={upload}>
      <label>Bank statement CSV, XLSX or OFX<input name="statement" type="file" accept=".csv,.xlsx,.ofx,text/csv,application/x-ofx" required /></label>
      <button className="button" disabled={busy}>Import statement</button>
    </form>}
    {error && <p className="notice error" role="alert">{error}</p>}
    {message && <p className="notice" role="status">{message}</p>}
    <Resource<Bank[]> api={api} path="/bank" version={version}>{items => {
      const query = filter.toLowerCase();
      const visible = items.filter(row => (status === "All" || row.status === status) &&
        `${row.reference} ${row.memo}`.toLowerCase().includes(query));
      const selected = visible.find(row => row.reference === rowId) ?? visible[0];
      return <>
        <div className="toolstrip">
          <label>Search <input type="search" value={filter} onChange={e => setFilter(e.target.value)} /></label>
          <label>Status <select value={status} onChange={e => setStatus(e.target.value)}>
            {["All", "Matched", "Review", "Unmatched"].map(value => <option key={value}>{value}</option>)}
          </select></label>
        </div>
        <div className="reconcile-grid">
          <section className="panel"><div className="panel-heading"><h2>Bank transactions</h2></div>
            {visible.map(row => <button className="bank-row" type="button" key={row.reference}
              aria-pressed={selected?.reference === row.reference} onClick={() => setRowId(row.reference)}>
              <span><strong>{row.memo || row.reference}</strong><small>{row.booked} · {row.status}</small></span>
              <strong>{money(row.amount)}</strong>
            </button>)}
            {!visible.length && <p className="empty">No bank transactions match these filters.</p>}
          </section>
          <section className="panel"><div className="panel-heading"><h2>Suggested matches</h2></div>
            {selected?.suggestions.map(candidate => <div className="candidate" key={candidate.journal_id}>
              <strong>{candidate.booked}</strong><p>{candidate.reason}</p><code>{candidate.journal_id}</code>
              {identity.role === "approver" && <button className="button primary" disabled={busy} onClick={() => action(async () => {
                await api(`/bank/${encodeURIComponent(selected.reference)}/match`, json({ journal_id: candidate.journal_id }));
                return "Bank transaction matched.";
              })}>Confirm match</button>}
            </div>)}
            {selected?.groups.map(candidate => <div className="candidate" key={candidate.journal_ids.join(",")}>
              <strong>{money(candidate.amount)}</strong><p>{candidate.reason}</p>
              {candidate.journal_ids.map(id => <p key={id}><code>{id}</code></p>)}
              {identity.role === "approver" && <button className="button primary" disabled={busy} onClick={() => action(async () => {
                await api("/bank/" + encodeURIComponent(selected.reference) + "/group-match",
                  json({ journal_ids: candidate.journal_ids }));
                return "Bank transaction matched to two journals.";
              })}>Confirm grouped match</button>}
            </div>)}
            {!selected?.suggestions.length && !selected?.groups.length && <p className="empty">{selected?.status === "Matched" ?
              "This transaction already has a linked journal." : "No exact cash journal match."}</p>}
            {selected && <BankBatchReview key={selected.reference} row={selected} api={api}
              approver={identity.role === "approver"} version={version} refresh={refresh} />}
          </section>
          <section className="panel"><div className="panel-heading"><h2>Details</h2></div>
            {selected && <dl className="details"><dt>Reference</dt><dd>{selected.reference}</dd><dt>Amount</dt><dd>{money(selected.amount)}</dd>
              <dt>State</dt><dd>{selected.status}</dd>{selected.group_journal_ids.map(id => <dd key={id}><code>{id}</code></dd>)}{selected.journal_id && <><dt>Posted journal</dt><dd><code>{selected.journal_id}</code></dd></>}</dl>}
          </section>
        </div>
      </>;
    }}</Resource>
  </>;
}
