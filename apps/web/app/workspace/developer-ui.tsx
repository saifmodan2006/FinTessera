"use client";

import { useState } from "react";
import { AccountingAssistant } from "./accounting-assistant";
import { Resource, Table } from "./workspace";
import type { Api } from "./types";

type Agent = { id: string; purpose: string; allowed_tools: string[]; permissions: string[] };
type AgentResult = { agent: string; tool: string; provider: string; model_calls: number; result: Record<string, unknown> };
type Connector = { id: string; capabilities: string[]; verification: string };

export function Agents({ api }: { api: Api }) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [result, setResult] = useState<AgentResult>();

  async function run(name: string) {
    setBusy(true);
    setError("");
    try { setResult(await api<AgentResult>(`/agents/${name}`, { method: "POST" })); }
    catch (err) { setError((err as Error).message); }
    finally { setBusy(false); }
  }

  return <>
    <AccountingAssistant api={api} />
    <section className="panel"><div className="panel-heading"><h2>Available agents</h2></div>
      <Resource<Agent[]> api={api} path="/agents" version={0}>{items => <Table
        headings={["Agent", "Tool", "Permission", "Action"]}
        rows={items.map(item => [item.purpose, item.allowed_tools.join(", "), item.permissions.join(", "),
          <button key={item.id} className="button" disabled={busy} onClick={() => run(item.id)}>Run {item.id.replaceAll("-", " ")}</button>])}
        empty="No agents are available." />}</Resource>
    </section>
    {error && <p className="notice error" role="alert">{error}</p>}
    {result && <section className="panel agent-output"><div className="panel-heading"><h2>Agent result</h2>
      <span className="pill">{result.model_calls} model calls</span></div>
      <p role="status">Completed {result.agent.replaceAll("-", " ")}.</p><pre>{JSON.stringify(result.result, null, 2)}</pre>
    </section>}
  </>;
}

export function Integrations({ api }: { api: Api }) {
  return <section className="panel"><div className="panel-heading"><h2>Connector capabilities</h2></div>
    <Resource<Connector[]> api={api} path="/connectors" version={0}>{items => <Table
      headings={["Connector", "Supported operations", "Verification"]}
      rows={items.map(item => [item.id, item.capabilities.map(cap => cap.replaceAll("_", " ")).join(", "), item.verification])}
      empty="No connector capabilities are available." />}</Resource>
  </section>;
}
