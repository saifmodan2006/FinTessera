"use client";

import { useState } from "react";
import type { FormEvent } from "react";
import type { Api, WorkspaceIdentity } from "./types";
import { json } from "./types";
import { Resource, human } from "./workspace";

const NAMES = {
  trial_balance: "Check trial balance", bank_review: "Review bank exceptions",
  invoice_review: "Review outstanding invoices", human_review: "Pause for independent review",
  simulate: "Simulate journal",
};
type NodeKind = keyof typeof NAMES;
type Node = { kind: NodeKind; proposal?: unknown };
type Definition = { title: string; nodes: Node[] };
type Version = Definition & { slug: string; version: number };
type Execution = { id: string; slug: string; version: number; owner: string; status: string; checkpoint: number;
  results: { kind: NodeKind; actor: string; result: unknown; checkpoint: number }[] };
type Template = Definition & { id: string };

export function WorkflowBuilder({ api, identity }: { api: Api; identity: WorkspaceIdentity }) {
  const [slug, setSlug] = useState("");
  const [title, setTitle] = useState("");
  const [version, setVersion] = useState(0);
  const [nodes, setNodes] = useState<Node[]>([]);
  const [proposal, setProposal] = useState("");
  const [add, setAdd] = useState<NodeKind>("trial_balance");
  const [refresh, setRefresh] = useState(0);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState("");
  const editable = identity.role === "preparer";

  function edit(next: Definition, id: string, revision: number) {
    setSlug(id);
    setTitle(next.title);
    setNodes(next.nodes);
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
    try {
      const node: Node = add === "simulate" ? {kind: add, proposal: JSON.parse(proposal)} : {kind: add};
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
          {nodes.map((node, i) => <li key={i}><strong>{NAMES[node.kind]}</strong><span className="actions">
            <button type="button" className="button" aria-label={"Move step " + (i + 1) + " up"} disabled={i === 0} onClick={() => move(i, -1)}>Up</button>
            <button type="button" className="button" aria-label={"Move step " + (i + 1) + " down"} disabled={i === nodes.length - 1} onClick={() => move(i, 1)}>Down</button>
            <button type="button" className="button" aria-label={"Remove step " + (i + 1)} onClick={() => setNodes(nodes.filter((_, j) => j !== i))}>Remove</button>
          </span></li>)}
        </ol>
        <label>Step type<select value={add} onChange={event => setAdd(event.target.value as NodeKind)}>
          {Object.entries(NAMES).map(([key, name]) => <option key={key} value={key}>{name}</option>)}
        </select></label>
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
      <Resource<Version[]> api={api} path="/workflows" version={refresh}>{items =>
        items.length ? <ul className="document-queue">{items.map(item => <li key={item.slug + item.version}>
          <span>{item.title} · Version {item.version}<br /><code>{item.slug}</code></span>{editable && <span className="actions">
            <button className="button" disabled={busy} onClick={() => edit(item, item.slug, item.version)}>Edit</button>
            <button className="button primary" disabled={busy} onClick={() => perform(async () => {
              await api("/workflows/" + item.slug + "/" + item.version + "/start", {method:"POST"});
              return "Started " + item.title + ".";
            })}>Start workflow</button>
          </span>}
        </li>)}</ul> : <p className="empty">No workflow versions saved.</p>}
      </Resource>
    </section>
    <section className="panel" aria-label="Execution history"><div className="panel-heading"><h2>Execution history</h2></div>
      <Resource<Execution[]> api={api} path="/workflow-runs" version={refresh}>{items =>
        items.length ? <ul className="execution-list">{items.map(item => {
          const canReview = item.status === "awaiting_review" && identity.role === "approver";
          const isOwner = identity.user === item.owner && editable;
          const canAdvance = item.status === "ready" && isOwner;
          const path = "/workflow-runs/" + item.id;
          return <li key={item.id}><strong>{item.slug}</strong> · v{item.version} · {human(item.status)} · {item.checkpoint} checkpoint(s)
            <div className="actions">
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
            {item.results.map(result => <details key={result.checkpoint}>
              <summary>{NAMES[result.kind]} · {result.actor}</summary><pre>{JSON.stringify(result.result, null, 2)}</pre>
            </details>)}
          </li>;
        })}</ul> : <p className="empty">No workflow executions recorded.</p>}
      </Resource>
    </section>
  </>;
}
