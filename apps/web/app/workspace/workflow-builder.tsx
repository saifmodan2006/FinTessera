"use client";

import { useState } from "react";
import type { FormEvent } from "react";
import type { Api, WorkspaceIdentity } from "./types";
import { json, money } from "./types";
import { Resource, human } from "./workspace";

const NAMES = {
  trial_balance: "Check trial balance", bank_review: "Review bank exceptions",
  invoice_review: "Review outstanding invoices", human_review: "Pause for independent review",
  simulate: "Simulate journal", branch: "Branch on trial balance", scheduler_failure: "Scheduled step failed",
  accounting_check: "Run accounting check",
  month_end_packet: "Prepare dated close packet",
};
const PERIODS = {
  workflow_dates: "Saved workflow dates",
  previous_month: "Previous calendar month",
  current_month: "Current calendar month",
  previous_fiscal_period: "Previous fiscal period",
  reporting_period: "Configured reporting period",
  custom_range: "Custom date range",
};
type PeriodMode = keyof typeof PERIODS;
type NodeKind = Exclude<keyof typeof NAMES, "scheduler_failure">;
type Node = { kind: NodeKind; proposal?: unknown; balanced_next?: number; unbalanced_next?: number; agent?: string;
  period_start?: string; period_end?: string; evidence?: unknown };
type Definition = { title: string; nodes: Node[] };
type Version = Definition & { slug: string; version: number };
type Execution = { id: string; slug: string; version: number; owner: string; status: string; checkpoint: number;
  results: { kind: keyof typeof NAMES; actor: string; result: unknown; checkpoint: number }[] };
type Template = Definition & { id: string };
type Schedule = {id: string; slug: string; version: number; owner: string; every_seconds: number; next_due: number;
  enabled: boolean; period_options?: {mode: PeriodMode}; last_exception?: string};
type CloseExport = {
  status: string;
  packet: { company: string; period_start: string; period_end: string; snapshot_sha256: string;
    exceptions: Record<string, number>; manual_review: string[]; period_profit_and_loss: Record<string, number>;
    supporting_checks?: { adjustments: {reference: string; explanation: string; problem: string | null;
      simulation: {profit_change: number} | null}[] } };
};

export function WorkflowBuilder({ api, identity }: { api: Api; identity: WorkspaceIdentity }) {
  const [slug, setSlug] = useState("");
  const [title, setTitle] = useState("");
  const [version, setVersion] = useState(0);
  const [nodes, setNodes] = useState<Node[]>([]);
  const [proposal, setProposal] = useState("");
  const [yes, setYes] = useState("");
  const [no, setNo] = useState("");
  const [interval, setIntervalValue] = useState("3600");
  const [periodMode, setPeriodMode] = useState<PeriodMode>("workflow_dates");
  const [periodStart, setPeriodStart] = useState("");
  const [periodEnd, setPeriodEnd] = useState("");
  const [add, setAdd] = useState<NodeKind>("trial_balance");
  const [agent, setAgent] = useState("audit");
  const [closeMonth, setCloseMonth] = useState("");
  const [closeEvidence, setCloseEvidence] = useState("");
  const [packetId, setPacketId] = useState("");
  const [refresh, setRefresh] = useState(0);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState("");
  const editable = identity.role === "preparer";

  function edit(next: Definition, id: string, revision: number) {
    setSlug(id);
    setTitle(next.title);
    setNodes(next.nodes);
    setCloseEvidence("");
    setVersion(revision);
  }

  async function perform(action: () => Promise<string>) {
    setBusy(true);
    setError("");
    setMessage("");
    try { setMessage(await action()); setRefresh(count => count + 1); }
    catch (issue) { setError((issue as Error).message); }
    finally { setBusy(false); }
  }

  function append() {
    setError("");
    if (add === "month_end_packet") {
      if (!/^\d{4}-\d{2}$/.test(closeMonth) || nodes.length) {
        setError("Choose a calendar month and start with an empty workflow for the close packet.");
        return;
      }
      const [year, month] = closeMonth.split("-").map(Number);
      const endDay = new Date(Date.UTC(year, month, 0)).getUTCDate();
      let evidence: unknown;
      if (closeEvidence.trim()) {
        try {
          evidence = JSON.parse(closeEvidence);
          if (!evidence || typeof evidence !== "object" || Array.isArray(evidence)) throw new Error();
        } catch {
          setError("Enter a JSON object containing normalized close evidence.");
          return;
        }
      }
      setNodes([{kind: add, period_start: `${closeMonth}-01`, period_end: `${closeMonth}-${endDay}`, evidence},
        {kind: "human_review"}]);
      return;
    }
    try {
      const node: Node = add === "simulate" ? {kind: add, proposal: JSON.parse(proposal)}
        : add === "branch" ? {kind: add, balanced_next: Number(yes), unbalanced_next: Number(no)}
        : add === "accounting_check" ? {kind: add, agent} : {kind: add};
      setNodes([...nodes, node]);
    } catch { setError("Enter a valid proposal JSON object to add this step."); }
  }

  function move(index: number, offset: number) {
    const list = [...nodes];
    [list[index], list[index + offset]] = [list[index + offset], list[index]];
    setNodes(list);
  }

  function save(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    void perform(async () => {
      const saved = await api<Version>("/workflows/" + encodeURIComponent(slug), {
        ...json({ expected_version: version, definition: { title, nodes } }), method:"PUT",
      });
      edit(saved, saved.slug, saved.version);
      return "Saved workflow version " + saved.version + ".";
    });
  }

  return <>
    {error && <p className="notice error" role="alert">{error}</p>}
    {message && <p className="notice" role="status">{message}</p>}
    {editable && <section className="panel upload-panel">
      <form onSubmit={save} className="workflow-form">
        <h2>Workflow editor</h2>
        <Resource<Template[]> api={api} path="/workflows/templates" version={0}>{templates =>
          <div className="actions">{templates.map(item => <button type="button" className="button" key={item.id}
            onClick={() => edit(item, item.id, 0)}>{item.title}</button>)}</div>}
        </Resource>
        <label>Identifier<input required pattern={"[a-z0-9][a-z0-9\\-]{0,59}"} value={slug} disabled={version > 0} onChange={event => setSlug(event.target.value)} /></label>
        <label>Workflow title<input required maxLength={100} value={title} onChange={event => setTitle(event.target.value)} /></label>
        <ol className="workflow-steps">
          {nodes.map((node, i) => <li key={i}><strong>{NAMES[node.kind]}</strong>
            {node.period_start && <p>{node.period_start} to {node.period_end}</p>}
            {node.evidence !== undefined && <details><summary>Supporting evidence inputs</summary>
              <pre>{JSON.stringify(node.evidence, null, 2)}</pre></details>}
            {node.kind === "branch" && <p>Balanced → {node.balanced_next} · Unbalanced → {node.unbalanced_next}</p>}
            {node.agent && <p>{node.agent.replaceAll("-", " ")}</p>}<span className="actions">
            <button type="button" className="button" aria-label={"Move step " + (i + 1) + " up"} disabled={i === 0} onClick={() => move(i, -1)}>Up</button>
            <button type="button" className="button" aria-label={"Move step " + (i + 1) + " down"} disabled={i === nodes.length - 1} onClick={() => move(i, 1)}>Down</button>
            <button type="button" className="button" aria-label={"Remove step " + (i + 1)} onClick={() => setNodes(nodes.filter((_, j) => j !== i))}>Remove</button>
          </span></li>)}
        </ol>
        <label>Step type<select value={add} onChange={event => setAdd(event.target.value as NodeKind)}>
          {Object.entries(NAMES).filter(([key]) => key !== "scheduler_failure").map(([key, name]) => <option key={key} value={key}>{name}</option>)}
        </select></label>
        {add === "month_end_packet" && <><label>Accounting month
          <input type="month" value={closeMonth} onChange={event => setCloseMonth(event.target.value)} />
        </label><label>Supporting evidence JSON (optional)
          <textarea rows={4} value={closeEvidence} onChange={event => setCloseEvidence(event.target.value)}
            aria-describedby="close-evidence-format" />
        </label>
          <p id="close-evidence-format">Use normalized expected invoices, statements, purchase records and adjustment proposals.</p>
        </>}
        {add === "accounting_check" && <Resource<{id:string; purpose:string}[]> api={api} path="/agents" version={0}>
          {items => <label>Accounting check<select value={agent} onChange={event => setAgent(event.target.value)}>
            {items.map(item => <option key={item.id} value={item.id}>{item.purpose}</option>)}
          </select></label>}
        </Resource>}
        {add === "branch" && <>
          <p>Enter forward step numbers. To end the workflow, use one past the final step.</p>
          <label>Step if balanced<input type="number" min={2} max={13} value={yes} onChange={event => setYes(event.target.value)} /></label>
          <label>Step if unbalanced<input type="number" min={2} max={13} value={no} onChange={event => setNo(event.target.value)} /></label>
        </>}
        {add === "simulate" && <label>Journal proposal JSON
          <textarea rows={4} value={proposal} onChange={event => setProposal(event.target.value)} /></label>}
        <div className="actions">
          <button type="button" className="button" disabled={busy || nodes.length >= 12} onClick={append}>Add step</button>
          <button className="button primary" disabled={busy || !nodes.length}>Save version</button>
          <button type="button" className="button" onClick={() => edit({title:"",nodes:[]}, "", 0)}>New definition</button>
        </div>
      </form>
    </section>}
    <section className="panel" aria-label="Saved versions"><div className="panel-heading"><h2>Saved versions</h2></div>
      {editable && <label className="report-date">Schedule interval in seconds<input type="number" min={60} max={2678400} value={interval} onChange={event => setIntervalValue(event.target.value)} /></label>}
      {editable && <div className="actions">
        <label>Close schedule period
          <select value={periodMode} onChange={event => setPeriodMode(event.target.value as PeriodMode)}>
            {Object.entries(PERIODS).map(([mode, label]) => <option key={mode} value={mode}>{label}</option>)}
          </select>
        </label>
        {periodMode === "custom_range" && <>
          <label>Start date<input type="date" value={periodStart} onChange={event => setPeriodStart(event.target.value)} /></label>
          <label>End date<input type="date" value={periodEnd} onChange={event => setPeriodEnd(event.target.value)} /></label>
        </>}
      </div>}
      <Resource<Version[]> api={api} path="/workflows" version={refresh}>{items =>
        items.length ? <ul className="document-queue">{items.map(item => <li key={item.slug + item.version}>
          <span>{item.title} · Version {item.version}<br /><code>{item.slug}</code></span>{editable && <span className="actions">
            <button className="button" disabled={busy} onClick={() => edit(item, item.slug, item.version)}>Edit</button>
            <button className="button primary" disabled={busy} onClick={() => perform(async () => {
              await api("/workflows/" + item.slug + "/" + item.version + "/start", {method:"POST"});
              return "Started " + item.title + ".";
            })}>Start workflow</button>
            <button className="button" disabled={busy} onClick={() => perform(async () => {
              const period = item.nodes[0]?.kind === "month_end_packet" && periodMode !== "workflow_dates"
                ? {mode: periodMode, ...(periodMode === "custom_range" && {start: periodStart, end: periodEnd})}
                : undefined;
              await api("/workflows/" + item.slug + "/" + item.version + "/schedule",
                json({every_seconds:Number(interval), ...(period && {period})}));
              return "Saved recurring workflow schedule.";
            })}>Schedule workflow</button>
          </span>}
        </li>)}</ul> : <p className="empty">No workflow versions saved.</p>}
      </Resource>
    </section>
    <section className="panel" aria-label="Recurring schedules"><div className="panel-heading"><h2>Recurring schedules</h2></div>
      <Resource<Schedule[]> api={api} path="/workflow-schedules" version={refresh}>{items =>
        items.length ? <ul className="document-queue">{items.map(item => <li key={item.id}>
          <span>{item.slug} · v{item.version} · {item.enabled ? new Date(item.next_due * 1000).toLocaleString() : "Paused"}
            {item.period_options && <><br />{PERIODS[item.period_options.mode]}</>}
            {item.last_exception && <><br />{item.last_exception}</>}
          </span>
          {editable && item.owner === identity.user && <button className="button" disabled={busy}
            onClick={() => perform(async () => {
              await api("/workflow-schedules/" + item.id + (item.enabled ? "/disable" : "/resume"), {method:"POST"});
              return item.enabled ? "Schedule paused." : "Schedule resumed.";
            })}>{item.enabled ? "Pause schedule" : "Resume schedule"}</button>}
        </li>)}</ul> : <p className="empty">No recurring workflow schedules saved.</p>}
      </Resource>
    </section>
    <section className="panel" aria-label="Execution history"><div className="panel-heading"><h2>Execution history</h2></div>
      <Resource<Execution[]> api={api} path="/workflow-runs" version={refresh}>{items =>
        items.length ? <ul className="execution-list">{items.map(item => {
          const canReview = item.status === "awaiting_review" && identity.role === "approver";
          const isOwner = identity.user === item.owner && editable;
          const canAdvance = item.status === "ready" && isOwner;
          const path = "/workflow-runs/" + item.id;
          const hasPacket = item.results.some(result => result.kind === "month_end_packet");
          return <li key={item.id}><strong>{item.slug}</strong> · v{item.version} · {human(item.status)} · {item.results.length} checkpoint(s)
            <div className="actions">
              {hasPacket && <button type="button" className="button" aria-expanded={packetId === item.id}
                onClick={() => setPacketId(packetId === item.id ? "" : item.id)}>Inspect close package</button>}
              {(canReview || canAdvance) && <button className="button primary" disabled={busy} onClick={() => perform(async () => {
                await api(path + "/advance", json({checkpoint:item.checkpoint}));
                return canReview ? "Review checkpoint confirmed." : "Workflow checkpoint recorded.";
              })}>{canReview ? "Confirm checkpoint review" : "Run next step"}</button>}
              {isOwner && (item.status === "ready" || item.status === "awaiting_review")
                && <button className="button" disabled={busy} onClick={() => perform(async () => {
                  await api(path + "/cancel", {method:"POST"});
                  return "Workflow execution cancelled.";
                })}>Cancel execution</button>}
            </div>
            {hasPacket && packetId === item.id && <Resource<CloseExport> api={api} version={refresh} path={path + "/close-package"}>
              {packageData => <section aria-label="Close preparation package">
                <h3>{packageData.packet.company} · {packageData.packet.period_end}</h3>
                <p>{packageData.status === "outdated" ? "Outdated. Prepare a fresh close packet for review." : human(packageData.status)}</p>
                <p>Period profit {money(packageData.packet.period_profit_and_loss.profit)}</p>
                <dl className="details">{Object.entries(packageData.packet.exceptions).map(([name, count]) =>
                  <div key={name}><dt>{human(name)}</dt><dd>{count}</dd></div>)}</dl>
                <p>Independent review covers {packageData.packet.manual_review.join(", ").toLowerCase()}.</p>
                {editable && ["awaiting_review", "completed"].includes(packageData.status) &&
                  <button type="button" className="button" disabled={busy} onClick={() => perform(async () => {
                    const cases = await api<unknown[]>(path + "/accounting-cases", {method:"POST"});
                    return cases.length ? `${cases.length} close case(s) available in Exceptions.` : "No tracked close findings.";
                  })}>Collect accounting cases</button>}
                {packageData.packet.supporting_checks?.adjustments.map(adjustment => <div key={adjustment.reference}>
                  <h4>{adjustment.reference}</h4><p>{adjustment.explanation}</p>
                  {adjustment.simulation && <p>Profit change {money(adjustment.simulation.profit_change)}</p>}
                  {adjustment.problem && <p>{adjustment.problem}</p>}
                  {editable && (isOwner || packageData.status === "completed") &&
                    ["awaiting_review", "completed"].includes(packageData.status) && adjustment.simulation &&
                    <button type="button" className="button" disabled={busy} onClick={() => perform(async () => {
                      const query = new URLSearchParams({reference: adjustment.reference});
                      await api(path + "/close-adjustment?" + query, {method: "POST"});
                      return "Adjustment draft saved. Open Approvals for independent review.";
                    })}>Prepare adjustment draft</button>}
                </div>)}
                <button type="button" className="button" onClick={() => {
                  const url = URL.createObjectURL(new Blob([JSON.stringify(packageData, null, 2)], {type: "application/json"}));
                  const link = document.createElement("a");
                  link.href = url;
                  link.download = `close-${packageData.packet.period_end}-${item.id}.json`;
                  link.click();
                  window.setTimeout(() => URL.revokeObjectURL(url), 1000);
                }}>Download close package</button>
              </section>}
            </Resource>}
            {item.results.map(result => <details key={result.checkpoint}>
              <summary>{NAMES[result.kind]} · {result.actor}</summary><pre>{JSON.stringify(result.result, null, 2)}</pre>
            </details>)}
          </li>;
        })}</ul> : <p className="empty">No workflow executions recorded.</p>}
      </Resource>
    </section>
  </>;
}
